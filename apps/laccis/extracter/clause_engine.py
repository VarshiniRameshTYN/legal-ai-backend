"""
laccis/extracter/clause_engine.py — clause parsing & classification.

Ported 1:1 from Tools/LACCIS-new/extracter/clause_engine.py. spaCy is
optional — if the model cannot be loaded at import time, classification
gracefully falls back to regex + keyword scoring.
"""

import os
import re
import uuid
from typing import Any, Dict, List, Optional


# Attempt to load spaCy (optional — graceful fallback if missing)
try:
    import spacy

    _nlp = spacy.load("en_core_web_sm")
except (OSError, ImportError):
    _nlp = None


# ──────────────────────────────────────────────────────────────────────────────
# Structural parsing helpers
# ──────────────────────────────────────────────────────────────────────────────

def is_mostly_title_case(text: str) -> bool:
    words = text.split()
    if not words:
        return False
    if text.isupper():
        return True
    cap_count = sum(1 for w in words if w[0].isupper())
    return (cap_count / len(words)) >= 0.5


def extract_structural_id(text: str) -> Optional[str]:
    text_clean = text.strip()
    if len(text_clean) < 2 or len(text_clean) > 120:
        return None

    # Numbered heading: "1. Heading Title"
    m = re.match(r"^(\d+\.\s+.+)$", text_clean)
    if m:
        heading_text = m.group(1)
        if re.match(r"^\d+\.\d+", text_clean):
            return None
        if text_clean.endswith(('.', ';', ',')):
            return None
        title_part = re.sub(r"^\d+\.\s+", "", heading_text)
        if not is_mostly_title_case(title_part):
            return None
        return heading_text

    # ALL-CAPS heading — very common in NDAs/MSAs, e.g. "CONFIDENTIALITY OBLIGATIONS"
    if text_clean.isupper():
        words = text_clean.split()
        if 1 <= len(words) <= 8 and not text_clean.endswith((',', ';')):
            return text_clean

    return None


# ──────────────────────────────────────────────────────────────────────────────
# Clause classification
# ──────────────────────────────────────────────────────────────────────────────

_TITLE_RULES: List = [
    ("Header", [
        r"non.?disclosure\s+agreement",
        r"mutual\s+non.?disclosure",
        r"this\s+agreement\s+(is\s+)?entered\s+into",
        r"entered\s+into\s+as\s+of",
        r"by\s+and\s+between",
        r"witnesseth",
        r"now,?\s+therefore",
        r"in\s+witness\s+whereof",
        r"preamble",
        r"recitals",
        r"parties\s+hereto",
        r"\bname:\s*m/s\b",
        r"\baddress:",
        r"sign\s+here",
        r"print\s+name",
        r"on\s+behalf\s+of",
        r"for\s+and\s+on\s+behalf",
    ]),
    ("Termination", [
        r"\btermination\b",
        r"effect\s+of\s+termination",
        r"consequences\s+of\s+termination",
        r"rights\s+upon\s+termination",
    ]),
    ("Term", [
        r"\bterm\s+of\s+(this\s+)?agreement\b",
        r"\bduration\s+of\b",
        r"\bcommencement\s+date\b",
        r"\binitial\s+term\b",
        r"\brenewal\s+term\b",
    ]),
    ("Confidentiality", [
        r"\bconfidentiality\b",
        r"non.?disclosure\b",
        r"confidential\s+information",
        r"proprietary\s+information",
    ]),
    ("Indemnity", [
        r"\bindemnif",
        r"\bindemnity\b",
        r"\bhold\s+harmless\b",
    ]),
    ("Limitation of Liability", [
        r"\blimitation\s+of\s+liability\b",
        r"\bliability\s+limit",
        r"\bcap\s+on\s+liability\b",
        r"\bmaximum\s+liability\b",
        r"\bin\s+no\s+event\s+shall",
    ]),
    ("Warranty", [
        r"\brepresentations?\s+and\s+warranties\b",
        r"\bwarranty\b",
        r"\bwarranties\b",
        r"\bwarrants\s+that\b",
        r"\bdisclaimer\s+of\s+warranties\b",
    ]),
    ("Intellectual Property Rights", [
        r"\bintellectual\s+property\b",
        r"\bip\s+rights\b",
        r"\bproprietary\s+rights\b",
        r"\bownership\s+of\s+(work|ip|intellectual)\b",
        r"\bcopyright\b",
    ]),
    ("Data Protection and Security", [
        r"\bdata\s+protection\b",
        r"\bdata\s+security\b",
        r"\bgdpr\b",
        r"\bprivacy\s+policy\b",
        r"\bpersonal\s+data\b",
    ]),
    ("Governing Law / Jurisdiction / Dispute Resolution", [
        r"\bgoverning\s+law\b",
        r"\bapplicable\s+law\b",
        r"\bdispute\s+resolution\b",
        r"\bjurisdiction\b",
        r"\barbitration\b",
        r"\bmediation\b",
        r"\bexpert\s+determination\b",
    ]),
    ("Force Majeure", [
        r"\bforce\s+majeure\b",
        r"\bact\s+of\s+god\b",
        r"\bbeyond\s+(the\s+)?reasonable\s+control\b",
    ]),
    ("Assignment", [
        r"\bassignment\b",
        r"\bassign\s+this\s+agreement\b",
        r"\btransfer\s+of\s+(rights|obligations)\b",
    ]),
    ("Entire Agreement", [
        r"\bentire\s+agreement\b",
        r"\bintegration\s+clause\b",
        r"\bsupersedes\s+all\s+prior\b",
        r"\bmerger\s+clause\b",
    ]),
    ("Severability", [
        r"\bseverability\b",
        r"\bif\s+any\s+provision.*invalid\b",
        r"\binvalid.*provision.*severed\b",
    ]),
    ("Notices", [
        r"\bnotices\b",
        r"\bwritten\s+notice\b",
        r"\bnotifications?\s+to\s+(the\s+)?parties\b",
    ]),
    ("Payment Terms", [
        r"\bpayment\s+terms\b",
        r"\bfees\s+and\s+payment\b",
        r"\bcompensation\b",
        r"\binvoic",
    ]),
    ("Deliverables", [
        r"\bdeliverables\b",
        r"\bwork\s+product\b",
        r"\bmilestones?\b",
        r"\bacceptance\s+criteria\b",
    ]),
    ("Service Levels (SLA)", [
        r"\bservice\s+level",
        r"\bsla\b",
        r"\buptime\b",
        r"\bdowntime\b",
    ]),
    ("Relationship", [
        r"\bindependent\s+contractor\b",
        r"\brelationship\s+of\s+(the\s+)?parties\b",
        r"\bnot\s+(an?\s+)?employee\b",
    ]),
    ("Purpose", [
        r"\bpurpose\s+of\s+(this\s+)?agreement\b",
        r"\bscope\s+of\s+(services|work)\b",
        r"\bengagement\s+description\b",
    ]),
    ("Audit Rights", [
        r"\baudit\s+rights?\b",
        r"\bright\s+to\s+audit\b",
        r"\brecord\s+keeping\b",
    ]),
    ("Non-Solicitation", [
        r"\bnon.?solicitation\b",
        r"\bsolicitation\s+of\s+employees\b",
        r"\bnot\s+to\s+solicit\b",
    ]),
    ("Non-Compete", [
        r"\bnon.?compete\b",
        r"\bnon.?competition\b",
        r"\brestrictive\s+covenant\b",
    ]),
    ("Referrer's Responsibilities", [
        r"\breferrer.?s\s+responsibilities\b",
        r"\breferrer\s+obligations\b",
        r"\breferral\s+partner\s+obligations\b",
    ]),
    ("Solution Provider's Responsibilities", [
        r"\bsolution\s+provider.?s\s+responsibilities\b",
        r"\bsolution\s+provider\s+obligations\b",
        r"\bcompany\s+obligations\b",
        r"\bcompany\s+responsibilities\b",
    ]),
    ("Referral Fee", [
        r"\breferral\s+fees?\b",
        r"\bcommission\b",
        r"\bfinder.?s\s+fee\b",
    ]),
    ("Joint Notification Clause", [
        r"\bjoint\s+notification\b",
        r"\bmutual\s+notice\b",
    ]),
    ("Visibility & Reporting Rights", [
        r"\bvisibility\b",
        r"\breporting\s+rights?\b",
        r"\breporting\s+obligations?\b",
    ]),
    ("Non-Circumvention", [
        r"\bnon.?circumvention\b",
        r"\bbypass\b",
    ]),
    ("Exclusivity", [
        r"\bexclusivity\b",
        r"\bexclusive\b",
    ]),
    ("Amendments", [
        r"\bamendments?\b",
        r"\bmodifications?\b",
        r"\bvariation\b",
    ]),
]

_BODY_RULES: Dict[str, List] = {
    "Confidentiality":            [("confidential", 2), ("non-disclosure", 3), ("proprietary information", 3), ("trade secret", 3), ("secrecy", 2)],
    "Indemnity":                  [("indemnify", 3), ("hold harmless", 3), ("defend", 2), ("indemnification", 3), ("losses and damages", 2)],
    "Limitation of Liability":    [("limitation of liability", 4), ("consequential damages", 3), ("indirect damages", 3), ("maximum liability", 3), ("in no event shall", 3), ("cap on liability", 4)],
    "Warranty":                   [("warrant", 2), ("warranty", 2), ("warranties", 2), ("merchantability", 3), ("fitness for a particular purpose", 3), ("as-is", 2), ("disclaimer", 2)],
    "Termination":                [("terminate this agreement", 3), ("written notice to terminate", 3), ("survival upon termination", 3), ("effect of termination", 4), ("termination for cause", 4), ("termination for convenience", 4)],
    "Term":                       [("initial term", 3), ("term of this agreement", 4), ("in force for a period", 3), ("automatically renew", 3), ("commencement date", 2), ("effective date", 1)],
    "Governing Law / Jurisdiction / Dispute Resolution": [("governed by the laws", 3), ("jurisdiction of", 2), ("courts of", 2), ("arbitration", 3), ("dispute resolution", 3), ("mediation", 2)],
    "Intellectual Property Rights": [("intellectual property", 3), ("ip rights", 3), ("copyright", 2), ("trademark", 2), ("patent", 2), ("license grant", 3), ("moral rights", 2)],
    "Data Protection and Security": [("personal data", 3), ("data protection", 3), ("gdpr", 4), ("privacy", 2), ("data breach", 3), ("security measures", 2)],
    "Force Majeure":              [("force majeure", 4), ("act of god", 3), ("pandemic", 2), ("beyond reasonable control", 3), ("unforeseeable", 2)],
    "Assignment":                 [("assignment", 2), ("assign this agreement", 3), ("successors and assigns", 3), ("transfer of rights", 3)],
    "Entire Agreement":           [("entire agreement", 4), ("supersedes", 3), ("prior agreements", 3), ("merger clause", 4)],
    "Severability":               [("severability", 4), ("if any provision", 2), ("invalid or unenforceable", 3), ("severed", 2)],
    "Notices":                    [("notice shall be", 3), ("written notice", 2), ("notice to the other party", 3)],
    "Payment Terms":              [("payment", 2), ("invoice", 2), ("fees", 1), ("billing", 2), ("taxes", 1), ("compensation", 2)],
    "Deliverables":               [("deliverables", 3), ("work product", 3), ("milestone", 2), ("acceptance criteria", 3)],
    "Service Levels (SLA)":       [("service level", 3), ("uptime", 3), ("downtime", 3), ("credit", 1), ("maintenance", 1)],
    "Relationship":               [("independent contractor", 4), ("not an employee", 3), ("employer-employee", 3)],
    "Non-Solicitation":           [("non-solicitation", 4), ("not to solicit", 3), ("solicitation of employees", 4)],
    "Non-Compete":                [("non-compete", 4), ("non-competition", 4), ("restrictive covenant", 3)],
    "Purpose":                    [("purpose of this agreement", 4), ("scope of services", 3), ("engagement description", 3)],
    "Referrer's Responsibilities": [("referrer responsibilities", 4), ("obligations of referrer", 3), ("referral partner", 3)],
    "Solution Provider's Responsibilities": [("solution provider", 3), ("company responsibilities", 3)],
    "Referral Fee":               [("referral fee", 4), ("commission", 3), ("payment of fees", 2)],
    "Joint Notification Clause":   [("joint notification", 4), ("notify jointly", 3)],
    "Visibility & Reporting Rights": [("reporting rights", 4), ("visibility", 3), ("reports", 2)],
    "Non-Circumvention":          [("non-circumvention", 4), ("circumvent", 3), ("bypass", 3)],
    "Exclusivity":                [("exclusivity", 4), ("exclusive basis", 3), ("sole provider", 3)],
    "Amendments":                 [("amended", 3), ("modified in writing", 3), ("modification", 2)],
}


def classify_clause(text: str) -> str:
    text_clean = text.strip()
    text_lower = text_clean.lower()
    title_zone = text_lower[:120]

    for pat in [
        r"^preamble", r"^non.disclosure agreement", r"^non–disclosure",
        r"^this non.?disclosure agreement", r"^this agreement is entered",
    ]:
        if re.search(pat, text_lower):
            return "Header"

    header_hits = sum(
        1 for pat in _TITLE_RULES[0][1]
        if re.search(pat, title_zone)
    )
    if header_hits >= 2:
        return "Header"

    title_scores: Dict[str, int] = {}
    for category, patterns in _TITLE_RULES:
        if category == "Header":
            continue
        for pat in patterns:
            if re.search(pat, title_zone):
                title_scores[category] = title_scores.get(category, 0) + 3

    if title_scores:
        best = max(title_scores, key=title_scores.__getitem__)
        if title_scores[best] >= 3:
            return best

    body_scores: Dict[str, int] = {}
    for category, kwds in _BODY_RULES.items():
        score = sum(w for kw, w in kwds if kw in text_lower)
        if score > 0:
            body_scores[category] = score

    if body_scores:
        best = max(body_scores, key=body_scores.__getitem__)
        if body_scores[best] >= 2:
            return best

    if _nlp:
        try:
            doc = _nlp(text_lower[:600])
            lemmas = " ".join(t.lemma_ for t in doc)
            lemma_scores: Dict[str, int] = {}
            for category, kwds in _BODY_RULES.items():
                s = sum(w for kw, w in kwds if kw in lemmas)
                if s > 0:
                    lemma_scores[category] = s
            if lemma_scores:
                best = max(lemma_scores, key=lemma_scores.__getitem__)
                if lemma_scores[best] >= 2:
                    return best
        except Exception:
            pass

    return "Other"


# ──────────────────────────────────────────────────────────────────────────────
# Text parsing
# ──────────────────────────────────────────────────────────────────────────────

def _split_inline_clauses(text: str) -> str:
    inline_pattern = re.compile(
        r'^(\d+\.\s+[A-Za-z][A-Za-z\s/\-]{0,70}):(\s+.+)$'
    )
    lines_out = []
    for line in text.splitlines():
        m = inline_pattern.match(line.strip())
        if m:
            heading_part = m.group(1).strip()
            body_part = m.group(2).strip()
            lines_out.append(heading_part)
            if body_part:
                lines_out.append(body_part)
        else:
            lines_out.append(line)
    return "\n".join(lines_out)


def _fallback_parse_paragraphs(text: str) -> List[Dict[str, Any]]:
    """Paragraph-level fallback for unstructured documents.

    Used when the structured heading parser finds nothing. Groups text on blank
    lines — each non-trivial paragraph becomes one clause block.
    """
    blocks = []
    current_page = 1
    current_para_lines: List[str] = []

    def _flush(page: int, lines: List[str]) -> None:
        para = "\n".join(lines).strip()
        if len(para) < 20:
            return
        heading = lines[0][:120] if lines else "Clause"
        blocks.append({"page_number": page, "heading": heading, "content": para})

    for line in text.splitlines():
        line_stripped = line.strip()
        page_match = re.match(r"^PAGE\s+(\d+)", line_stripped, re.IGNORECASE)
        if page_match:
            current_page = int(page_match.group(1))
            continue
        if not line_stripped or set(line_stripped) <= set("-="):
            if current_para_lines:
                _flush(current_page, current_para_lines)
                current_para_lines = []
        else:
            current_para_lines.append(line_stripped)

    if current_para_lines:
        _flush(current_page, current_para_lines)

    return blocks


def parse_text(text: str) -> List[Dict[str, Any]]:
    text = _split_inline_clauses(text)

    extracted_blocks = []
    current_page = 1
    current_heading = None
    current_content_lines: List[str] = []
    current_block_start_page = 1

    found_transition = False
    transition_keywords = ["NOW THEREFORE", "AGREE AS FOLLOWS", "WITNESSETH", "IT IS AGREED"]

    for line in text.splitlines():
        line_stripped = line.strip()

        page_match = re.match(r"^PAGE\s+(\d+)", line_stripped, re.IGNORECASE)
        if page_match:
            current_page = int(page_match.group(1))
            continue

        if not line_stripped:
            continue

        if not found_transition:
            for kw in transition_keywords:
                if kw in line_stripped.upper():
                    found_transition = True
                    break

        match = extract_structural_id(line_stripped)

        if match is not None:
            title_part = re.sub(r"^\d+\.\s+", "", match)
            is_strong_heading = title_part.isupper() or (
                len(title_part.split()) <= 5 and is_mostly_title_case(title_part)
            )

            if not found_transition and not is_strong_heading:
                continue

            if current_heading:
                full_content = "\n".join(current_content_lines).strip()
                extracted_blocks.append({
                    "page_number": current_block_start_page,
                    "heading": current_heading,
                    "content": full_content,
                })

            current_heading = match
            current_content_lines = []
            current_block_start_page = current_page
            found_transition = True
        else:
            if current_heading is None:
                continue
            current_content_lines.append(line_stripped)

    if current_heading:
        full_content = "\n".join(current_content_lines).strip()
        extracted_blocks.append({
            "page_number": current_block_start_page,
            "heading": current_heading,
            "content": full_content,
        })

    # If structured parsing found nothing, fall back to paragraph-level extraction
    # so any document (plain .docx, Google Docs export, etc.) produces reviewable clauses.
    if not extracted_blocks:
        extracted_blocks = _fallback_parse_paragraphs(text)

    return extracted_blocks


def parse_text_file(file_path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(file_path):
        print(f"Error: File not found at {file_path}")
        return []
    with open(file_path, "r", encoding="utf-8") as f:
        return parse_text(f.read())


# ──────────────────────────────────────────────────────────────────────────────
# Document processing
# ──────────────────────────────────────────────────────────────────────────────

def process_document(
    extracted_blocks: List[Dict[str, Any]],
    document: str = "Unknown",
    source: str = "unknown",
) -> List[Dict[str, Any]]:
    structured_records = []

    for block in extracted_blocks:
        heading = block.get("heading", "Clause").strip()
        body = block.get("content", "").strip()
        page_num = block.get("page_number", 1)

        full_text_for_class = f"{heading}\n{body}".strip()
        clause_type = classify_clause(full_text_for_class)

        if len(heading) > 150:
            heading = heading[:150] + "…"

        structured_records.append({
            "clause_id": f"CLZ-{uuid.uuid4().hex[:8].upper()}",
            "clause": clause_type,
            "content_id": f"CNT-{uuid.uuid4().hex[:8].upper()}",
            "content": full_text_for_class,
            "page_number": page_num,
            "document": document,
            "source": source,
        })

    return structured_records
