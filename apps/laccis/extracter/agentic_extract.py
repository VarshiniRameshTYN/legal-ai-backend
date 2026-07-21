"""
laccis/extracter/agentic_extract.py — LLM-based clause segmentation.

Drop-in alternative to clause_engine.parse_text_file() + process_document().
Output records carry the same core fields (clause_id, clause, content_id,
content, page_number, document, source) plus two new ones: `is_header` and
`risk_category` (see RISK_CATEGORIES below) — document_service.py derives
both for rule-based-extractor records too, so the rest of the pipeline never
has to care which extractor ran.

Clause identity (`clause`) is the heading VERBATIM from the document, not a
forced category — contract types (NDA/MSA/SOW/RA) have different clause sets,
and different parties name the "same" clause differently. Semantic matching
across that wording gap happens in the vector pipeline (Bedrock embeddings +
cosine similarity),
scoped by document/contract type — see vector_pipeline/retrieval/query.py.

trigger_extraction() (modules/laccis/services/document_service.py) tries this
first and falls back to the regex-based extracter automatically on any
failure (timeout, malformed output, degenerate result) — this module must
never be the sole path that determines whether an upload succeeds.
"""

import concurrent.futures
import re
from typing import Any, Dict, List, Optional, Tuple

from apps.laccis.utils.logger import logger


CHUNK_CHAR_THRESHOLD = 40_000  # below this, the whole document goes in one LLM call
PAGE_WINDOW_SIZE = 8           # pages per chunk when the document must be split
LLM_TIMEOUT_SECONDS = 60       # per-chunk hard timeout before falling back


class AgenticExtractionError(Exception):
    """Raised whenever the agentic path can't be trusted — caller must fall back."""


# Coarse, closed bucket used ONLY to pick a risk-keyword list in risk_tagger.py.
# Never shown to a user, never used for clause identity or semantic matching —
# the literal document heading (see extract_and_classify) is the actual clause
# identity now, since different contract types (NDA/MSA/SOW/RA) and different
# parties name the "same" clause differently (e.g. "Exit Clause" vs
# "Termination for Cause"). Matching across that wording gap is what the
# embedding/similarity comparison in the vector pipeline is for, not this label.
RISK_CATEGORIES = [
    "termination",
    "indemnification",
    "confidentiality",
    "payment",
    "liability",
    "ip",
    "other",
]


def _split_pages(text: str) -> List[Tuple[int, str]]:
    """Split extract_text_from_file()'s "PAGE n\\n----\\n..." output into
    (page_number, page_text) pairs, dropping the "----" separator lines."""
    pages: List[Tuple[int, str]] = []
    current_page = 1
    current_lines: List[str] = []

    def _flush() -> None:
        if current_lines:
            pages.append((current_page, "\n".join(current_lines)))

    for line in text.splitlines():
        stripped = line.strip()
        m = re.match(r"^PAGE\s+(\d+)\s*$", stripped, re.IGNORECASE)
        if m:
            _flush()
            current_page = int(m.group(1))
            current_lines = []
            continue
        if stripped and set(stripped) <= set("-="):
            continue
        current_lines.append(line)

    _flush()
    return pages


def _chunk_pages(pages: List[Tuple[int, str]]) -> List[List[Tuple[int, str]]]:
    total_chars = sum(len(t) for _, t in pages)
    if total_chars <= CHUNK_CHAR_THRESHOLD:
        return [pages]
    return [pages[i : i + PAGE_WINDOW_SIZE] for i in range(0, len(pages), PAGE_WINDOW_SIZE)]


def _render_chunk(chunk_pages: List[Tuple[int, str]]) -> str:
    return "\n\n".join(f"PAGE {p}\n{'-' * 20}\n{t}" for p, t in chunk_pages)


def _build_messages(chunk_text: str, carry_over_heading: Optional[str]):
    from langchain_core.messages import HumanMessage, SystemMessage

    risk_category_list = "\n".join(f"- {c}" for c in RISK_CATEGORIES)
    system = f"""You are a contract clause segmentation engine for a legal contract review platform.

Given the raw text of a contract excerpt (with PAGE markers), split it into individual clauses.

Rules:
1. Each clause is a contiguous, self-contained block of text — a heading (if present) plus its body.
2. "heading" MUST be the clause's heading EXACTLY as written in the document (verbatim — do not rename, normalize, or map it to any standard category). If a block genuinely has no heading, write a short literal label drawn from its first few words.
3. Preserve the original wording verbatim in "content" — do not summarize, paraphrase, or omit any text.
4. "is_header" is true only for the agreement's title/preamble/party/signature block (not a real clause). False for every actual clause.
5. "risk_category" is a SEPARATE, coarse internal tag — never shown to the user, only used to pick risk keywords. It MUST be exactly one of (case-sensitive):
{risk_category_list}
   Pick whichever is most topically related to the clause's content; use "other" if none fit. This is independent of "heading" — e.g. a clause headed "Exit Clause" discussing termination should still get risk_category "termination".
6. "page_number" is the page where the clause STARTS, based on the PAGE markers in the input.
7. Do not skip any part of the document — every paragraph of substantive text must belong to exactly one clause.
8. Return only the structured data — no commentary, no markdown."""

    human = chunk_text
    if carry_over_heading:
        human = (
            f"[Note: the previous excerpt ended mid-clause under heading "
            f"'{carry_over_heading}'. If this excerpt's opening text continues "
            f"that same clause, reuse the same heading verbatim.]\n\n{chunk_text}"
        )
    return [SystemMessage(content=system), HumanMessage(content=human)]


def _build_structured_model():
    from pydantic import BaseModel, Field

    class ExtractedClause(BaseModel):
        heading: str = Field(description="The clause heading exactly as written in the document — verbatim, not a normalized category.")
        content: str = Field(description="The full verbatim text of this clause, including its heading.")
        page_number: int = Field(description="The page number where this clause begins.")
        is_header: bool = Field(description="True only for the document's title/preamble/signature block, not a real clause.")
        risk_category: str = Field(description="One of the coarse internal risk-keyword buckets listed in the system prompt — not shown to users.")

    class ExtractedClauseList(BaseModel):
        clauses: List[ExtractedClause]

    return ExtractedClauseList


def _get_structured_llm():
    from apps.laccis.ai.llm.llm_factory import get_llm_instance

    llm = get_llm_instance()
    # Default max_tokens (tuned for chat replies elsewhere in LACCIS) is too
    # small here — extraction echoes back full verbatim clause text. bind()
    # is the cross-provider way to raise it per-call without touching the
    # shared factory's defaults.
    llm = llm.bind(max_tokens=8192)
    schema = _build_structured_model()
    # include_raw=True so one malformed clause object doesn't invalidate the
    # whole batch — strict pydantic validation of the *list* would otherwise
    # raise and discard every clause in the chunk, even the well-formed ones.
    return llm.with_structured_output(schema, include_raw=True)


def _invoke_with_timeout(structured_llm, messages, timeout: int = LLM_TIMEOUT_SECONDS):
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(structured_llm.invoke, messages)
        try:
            return future.result(timeout=timeout)
        except concurrent.futures.TimeoutError as exc:
            raise AgenticExtractionError(f"LLM call exceeded {timeout}s timeout") from exc


def _extract_clause_dicts(invoke_result: dict) -> List[Dict[str, Any]]:
    """Pull clause dicts out of a with_structured_output(include_raw=True)
    result, salvaging the raw tool-call args if strict parsing failed on any
    single item — partial-good-data beats an all-or-nothing crash here."""
    parsed = invoke_result.get("parsed")
    if parsed is not None:
        return [c.model_dump() for c in parsed.clauses]

    raw_msg = invoke_result.get("raw")
    tool_calls = getattr(raw_msg, "tool_calls", None) or []
    if not tool_calls:
        return []
    args = tool_calls[0].get("args", {})
    clauses = args.get("clauses", [])
    return clauses if isinstance(clauses, list) else []


def extract_and_classify(
    extracted_text: str,
    document: str = "Unknown",
    source: str = "unknown",
) -> List[Dict[str, Any]]:
    """LLM-based replacement for parse_text_file()+process_document(). Raises
    AgenticExtractionError (or lets underlying exceptions propagate) on any
    result the caller shouldn't trust — caller is expected to catch broadly
    and fall back to the regex-based extractor."""
    import uuid

    pages = _split_pages(extracted_text)
    if not pages:
        raise AgenticExtractionError("No pages parsed from extracted text")

    chunks = _chunk_pages(pages)
    structured_llm = _get_structured_llm()

    raw_clauses: List[Dict[str, Any]] = []
    carry_over_heading: Optional[str] = None

    for chunk_pages in chunks:
        chunk_text = _render_chunk(chunk_pages)
        messages = _build_messages(chunk_text, carry_over_heading)

        result = _invoke_with_timeout(structured_llm, messages)
        clauses = _extract_clause_dicts(result)
        if clauses:
            carry_over_heading = clauses[-1].get("heading")
        raw_clauses.extend(clauses)

    if not raw_clauses:
        raise AgenticExtractionError("LLM returned zero clauses")

    risk_category_set = set(RISK_CATEGORIES)
    records: List[Dict[str, Any]] = []

    for c in raw_clauses:
        content = (c.get("content") or "").strip()
        if len(content) < 10:
            continue

        heading = (c.get("heading") or "Clause").strip()
        if len(heading) > 150:
            heading = heading[:150] + "…"

        is_header = bool(c.get("is_header"))
        risk_category = c.get("risk_category") if c.get("risk_category") in risk_category_set else "other"
        full_content = content if content.startswith(heading) else f"{heading}\n{content}"

        try:
            page_number = int(c.get("page_number") or 1)
        except (TypeError, ValueError):
            page_number = 1

        records.append({
            "clause_id": f"CLZ-{uuid.uuid4().hex[:8].upper()}",
            "clause": heading,
            "content_id": f"CNT-{uuid.uuid4().hex[:8].upper()}",
            "content": full_content,
            "page_number": page_number,
            "document": document,
            "source": source,
            "is_header": is_header,
            "risk_category": risk_category,
        })

    if len(pages) >= 3 and len(records) <= 1:
        raise AgenticExtractionError(
            f"LLM returned a degenerate result ({len(records)} usable clause(s) for a {len(pages)}-page document)"
        )

    if not records:
        raise AgenticExtractionError("All LLM-returned clauses were filtered out as empty/invalid")

    logger.info(f"[AgenticExtract] {len(records)} clause(s) from {len(chunks)} chunk(s), {len(pages)} page(s)")
    return records
