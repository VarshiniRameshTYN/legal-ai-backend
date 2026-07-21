"""
laccis/services/comparison_service.py — LLM-based clause comparison.

Compares a client contract's clauses against the firm's standard template for the
same contract type in a SINGLE structured LLM call. This replaces the pgvector
cosine-similarity path: at laccis's scale (one contract vs one template, a few
thousand tokens each) both documents fit comfortably in the model's context, so
the LLM aligns each client clause to the standard AND judges risk with legal
understanding — catching semantic reversals ("shall indemnify" vs "shall NOT
indemnify") that lexical similarity misses.

Output is the same review-entry shape the frontend already consumes (risk,
matched_clause, llm_reasoning, status), so no FE change is needed.
"""

import concurrent.futures
from typing import List

from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.logger import logger

_LLM_TIMEOUT_SECONDS = 120
_AI_AUTHOR = "AI Legal Assistant"


def _clear_ai_suggestions(document_id: str) -> None:
    """Remove prior AI-generated pending suggestions so re-processing a document
    doesn't accumulate duplicates."""
    with laccis_cursor() as cur:
        cur.execute(
            "DELETE FROM laccis.clause_suggestions WHERE document_id = %s AND author = %s AND status = 'pending'",
            (document_id, _AI_AUTHOR),
        )

_SYSTEM = (
    "You are a senior contracts attorney reviewing a client's proposed {doc_type} "
    "against your firm's STANDARD template for that contract type. For EVERY client "
    "clause, (a) find the matching standard clause, (b) decide whether it materially "
    "deviates in LEGAL EFFECT — not merely wording — and (c) assign a risk of Low, "
    "Medium, or High with a concise rationale.\n\n"
    "Judge meaning, not surface similarity. Treat as High/Medium risk: a reversed "
    "obligation (an added or removed 'not'), a shifted or expanded indemnity or "
    "liability cap, a removed cure/notice period, broadened confidentiality carve-outs, "
    "or a new obligation with no counterpart in the standard. A clause that closely "
    "tracks the standard is Low risk. Return a verdict for EVERY client clause, keyed "
    "by its 0-based index.\n\n"
    "For each clause you rate Medium or High, ALSO provide a `suggested_revision`: a "
    "rewrite of the CLIENT clause that brings it back in line with the firm's standard "
    "— a drop-in replacement for that clause (same clause, corrected terms), not a "
    "commentary. For Low-risk clauses that already track the standard, leave "
    "`suggested_revision` empty."
)


def _build_schema():
    from pydantic import BaseModel, Field

    class ClauseVerdict(BaseModel):
        client_index: int = Field(description="0-based index of the client clause this verdict is for.")
        matched_standard_heading: str = Field(default="", description="Heading of the standard-template clause this client clause corresponds to; empty if there is no counterpart.")
        matched_standard_excerpt: str = Field(default="", description="A short (<=400 char) excerpt of the matched standard clause; empty if no counterpart.")
        risk: str = Field(description="Risk of the client clause vs the standard: exactly one of 'Low', 'Medium', 'High'.")
        rationale: str = Field(description="One or two sentences on what materially differs from the standard (in legal effect) and why it carries this risk; if it matches the standard, say so.")
        suggested_revision: str = Field(default="", description="For Medium/High risk clauses, a drop-in rewrite of the CLIENT clause that realigns it with the firm's standard. Empty for Low-risk clauses that already match.")

    class ContractReview(BaseModel):
        verdicts: List[ClauseVerdict]

    return ContractReview


def fetch_template_clauses(tenant_id: str, document_type: str, limit: int = 80) -> List[dict]:
    """The firm's standard (source='legal') clauses for a tenant + contract type.
    Falls back to shared/global templates (tenant_id='') if the tenant has none.

    Repeated template uploads accumulate clauses, so we dedupe by heading (keep
    the first occurrence) and cap the count to keep the comparison prompt bounded.
    """
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT clause, content
            FROM laccis.clauses
            WHERE source = 'legal' AND document = %s AND tenant_id = %s
            ORDER BY page_number, clause_id
            """,
            (document_type, tenant_id),
        )
        rows = cur.fetchall()
        if not rows:
            cur.execute(
                """
                SELECT clause, content
                FROM laccis.clauses
                WHERE source = 'legal' AND document = %s AND tenant_id = ''
                ORDER BY page_number, clause_id
                """,
                (document_type,),
            )
            rows = cur.fetchall()

    seen, out = set(), []
    for clause, content in rows:
        key = (clause or "").strip().lower()
        if key and key in seen:
            continue
        seen.add(key)
        out.append({"clause": clause, "content": content})
        if len(out) >= limit:
            break
    return out


def _base_entry(clause: dict) -> dict:
    return {
        "content_id": clause.get("content_id"),
        "clause_id": clause.get("clause_id"),
        "clause_type": clause.get("clause", "Unknown"),
        "risk_category": clause.get("risk_category", "other"),
        "content": clause.get("content", ""),
        "page_number": clause.get("page_number", 1),
    }


def compare_contract(client_clauses: List[dict], tenant_id: str, document_type: str,
                     document_id: str = None) -> List[dict]:
    """Return FE-shaped review entries (one per client clause) by comparing them,
    in a single LLM call, against the standard template for (tenant, type).

    When `document_id` is given, a pending redline suggestion is also created for
    each materially deviating clause (the LLM's proposed fix), so the legal team
    gets edits to accept/reject and the generated redline comes out pre-marked.
    """
    template_clauses = fetch_template_clauses(tenant_id, document_type)

    if not template_clauses:
        logger.info("[Compare] No standard template for tenant=%s document=%s", tenant_id, document_type)
        return [
            {**_base_entry(c), "risk": "Unscored", "similarity_score": None,
             "matched_clause": None, "llm_reasoning": None, "status": "no_template_available"}
            for c in client_clauses
        ]

    reviews: List = [None] * len(client_clauses)
    reviewable = []  # (index, clause)
    for i, c in enumerate(client_clauses):
        text = (c.get("content") or "").strip()
        if bool(c.get("is_header")) or len(text) <= 10:
            reviews[i] = {**_base_entry(c), "risk": "Low", "similarity_score": None,
                          "matched_clause": None, "llm_reasoning": None,
                          "status": "approved" if c.get("is_header") else "pending"}
        else:
            reviewable.append((i, c))

    verdicts = {}
    if reviewable:
        try:
            verdicts = _run_llm_compare(reviewable, template_clauses, document_type)
        except Exception as exc:
            logger.error("[Compare] LLM comparison failed: %s", exc)
            verdicts = {}

    # Replace prior AI suggestions up front so a re-run doesn't accumulate them.
    if document_id:
        try:
            _clear_ai_suggestions(document_id)
        except Exception as exc:
            logger.warning("[Compare] Could not clear old AI suggestions: %s", exc)

    for i, c in reviewable:
        v = verdicts.get(i)
        if not v:
            reviews[i] = {**_base_entry(c), "risk": "Unscored", "similarity_score": None,
                          "matched_clause": None, "llm_reasoning": None, "status": "comparison_unavailable"}
            continue
        risk = (v.get("risk") or "Medium").strip().capitalize()
        if risk not in ("Low", "Medium", "High"):
            risk = "Medium"
        excerpt = (v.get("matched_standard_excerpt") or "").strip()
        matched = {
            "content": excerpt,
            "clause": (v.get("matched_standard_heading") or "").strip() or None,
            "document_type": document_type,
        } if excerpt else None
        reviews[i] = {**_base_entry(c), "risk": risk, "similarity_score": None,
                      "matched_clause": matched, "llm_reasoning": v.get("rationale"), "status": "pending"}

        # Pre-populate a pending redline suggestion for material deviations, so
        # legal gets a proposed fix to accept/reject and the redline comes out
        # pre-marked (pending suggestions are applied as track-changes).
        revision = (v.get("suggested_revision") or "").strip()
        if document_id and revision and risk in ("Medium", "High"):
            try:
                from apps.laccis.services.clause_service import create_suggestion
                create_suggestion(
                    document_id=document_id,
                    content_id=c.get("content_id"),
                    original_text=c.get("content", ""),
                    suggested_text=revision,
                    author=_AI_AUTHOR,
                    tenant_id=tenant_id,
                )
            except Exception as exc:
                logger.warning("[Compare] Could not create suggestion for %s: %s", c.get("content_id"), exc)

    return reviews


def _run_llm_compare(reviewable, template_clauses, document_type) -> dict:
    """One structured LLM call; returns {client_index: verdict_dict}."""
    from langchain_core.messages import HumanMessage, SystemMessage
    from apps.laccis.ai.llm.llm_factory import get_llm_instance

    tmpl_block = "\n".join(f"- {t['clause']}: {t['content']}" for t in template_clauses)
    client_block = "\n".join(f"[{i}] {c.get('clause', 'Unknown')}: {c.get('content', '')}" for i, c in reviewable)

    human = (
        f"STANDARD TEMPLATE CLAUSES ({document_type}):\n{tmpl_block}\n\n"
        f"CLIENT CONTRACT CLAUSES (review each by its [index]):\n{client_block}"
    )
    messages = [SystemMessage(content=_SYSTEM.format(doc_type=document_type)), HumanMessage(content=human)]

    llm = get_llm_instance().bind(max_tokens=8192)
    structured = llm.with_structured_output(_build_schema(), include_raw=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        result = ex.submit(structured.invoke, messages).result(timeout=_LLM_TIMEOUT_SECONDS)

    parsed = result.get("parsed") if isinstance(result, dict) else result
    if parsed is None:
        raise RuntimeError("LLM comparison returned no parsed output")

    verdict_list = parsed.verdicts if hasattr(parsed, "verdicts") else parsed.get("verdicts", [])
    out = {}
    for v in verdict_list:
        vd = v.model_dump() if hasattr(v, "model_dump") else (v.dict() if hasattr(v, "dict") else dict(v))
        try:
            out[int(vd.get("client_index"))] = vd
        except (TypeError, ValueError):
            continue
    return out
