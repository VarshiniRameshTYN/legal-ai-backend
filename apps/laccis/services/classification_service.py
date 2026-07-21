"""
laccis/services/classification_service.py — contract-type auto-detection.

Given a contract's extracted text, classify it into one of the supported contract
types with a single lightweight LLM call. Used when the uploader chose
"Auto-detect" (didn't pick a type), so the system identifies the contract type
(per the BRD) instead of relying on a manual dropdown selection.
"""

import concurrent.futures

from apps.laccis.utils.logger import logger

_LLM_TIMEOUT_SECONDS = 60

# Canonical supported types — MUST match the template `document` values and the
# frontend dropdown options.
CONTRACT_TYPES = [
    "NDA", "MSA", "SOW", "RA",
    "Vendor Agreement", "Purchase Agreement", "Logistics Contract",
    "Lease Agreement", "Employment Agreement", "Others",
]


def _build_schema():
    from pydantic import BaseModel, Field

    class Classification(BaseModel):
        contract_type: str = Field(description="The single best-matching contract type from the allowed list.")
        confidence: str = Field(description="Confidence: exactly one of 'high', 'medium', 'low'.")

    return Classification


def detect_contract_type(text: str) -> dict:
    """Classify the contract's type from its text.

    Returns {"type": <one of CONTRACT_TYPES>, "confidence": "high"|"medium"|"low"}.
    Falls back to {"Others", "low"} if classification is not possible.
    """
    excerpt = (text or "").strip()[:4000]  # title + first clauses are enough
    if len(excerpt) < 20:
        return {"type": "Others", "confidence": "low"}

    try:
        from langchain_core.messages import HumanMessage, SystemMessage
        from apps.laccis.ai.llm.llm_factory import get_llm_instance

        allowed = ", ".join(CONTRACT_TYPES)
        system = (
            "You classify a legal contract into exactly one type, using its title and "
            "clauses. Choose the SINGLE best match from this list ONLY: " + allowed +
            ". If none fit, choose 'Others'."
        )
        llm = get_llm_instance().bind(max_tokens=256).with_structured_output(_build_schema(), include_raw=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            result = ex.submit(
                llm.invoke,
                [SystemMessage(content=system), HumanMessage(content="Contract text:\n\n" + excerpt)],
            ).result(timeout=_LLM_TIMEOUT_SECONDS)

        parsed = result.get("parsed") if isinstance(result, dict) else result
        ctype = (getattr(parsed, "contract_type", "") or "").strip()
        conf = (getattr(parsed, "confidence", "") or "low").strip().lower()

        match = next((t for t in CONTRACT_TYPES if t.lower() == ctype.lower()), None)
        if not match:
            return {"type": "Others", "confidence": "low"}
        if conf not in ("high", "medium", "low"):
            conf = "medium"
        return {"type": match, "confidence": conf}
    except Exception as exc:
        logger.warning("[Classify] contract-type detection failed: %s", exc)
        return {"type": "Others", "confidence": "low"}
