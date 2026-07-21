"""
laccis/views/report.py — downloadable Risk & Obligation Report (PDF).

Separate from the redline .docx export in `redline.py`: the redline is the
marked-up contract itself (track-changes, comments, suggestions baked in);
this report is a standalone risk/obligation summary PDF for stakeholders who
don't need the full clause-by-clause redline — same audience that uses the
"Obligation Summary" panel on the review screen, just exportable.

reportlab is imported lazily so Django boots without it installed.
"""

from __future__ import annotations

import json
from datetime import datetime
from io import BytesIO

from django.http import HttpResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.clause_service import get_review_data
from apps.laccis.services.document_service import REVIEWS_DIR, get_document
from apps.laccis.services.identity_service import resolve_request_user
from apps.laccis.utils.logger import logger
from apps.laccis.views.clauses import (
    _clauses_fallback_from_db,
    _normalize_review_clauses_list,
)

RISK_PRIORITY = {"High": 3, "Medium": 2, "Low": 1}

# Mirrors the high-signal categories in CLAUDE.md / risk_config.py / the
# frontend's obligation summary panel (DocumentReviewPage.tsx).
HIGH_SIGNAL_CATEGORIES = [
    ("Termination", ["termination"]),
    ("Indemnification", ["indemnity", "indemnification"]),
    ("Liability", ["liability"]),
    ("Payment", ["payment"]),
]


def _normalize_risk(value) -> str:
    v = str(value or "").strip()
    return f"{v[:1].upper()}{v[1:].lower()}" if v else "High"


def _is_high_signal(clause_type: str) -> bool:
    t = (clause_type or "").lower()
    return any(kw in t for _, kws in HIGH_SIGNAL_CATEGORIES for kw in kws)


def _build_obligation_summary(clauses: list) -> list:
    groups: dict = {}
    order: list = []
    for c in clauses:
        ctype = c.get("clause_type") or c.get("clause") or "Other"
        risk = _normalize_risk(c.get("risk"))
        if ctype not in groups:
            groups[ctype] = {
                "type": ctype,
                "count": 0,
                "highest_risk": risk,
                "high_signal": _is_high_signal(ctype),
            }
            order.append(ctype)
        g = groups[ctype]
        g["count"] += 1
        if RISK_PRIORITY.get(risk, 0) > RISK_PRIORITY.get(g["highest_risk"], 0):
            g["highest_risk"] = risk
    rows = [groups[t] for t in order]
    rows.sort(
        key=lambda g: (
            not g["high_signal"],
            -RISK_PRIORITY.get(g["highest_risk"], 0),
            -g["count"],
        )
    )
    return rows


def _find_missing_high_signal_terms(clauses: list) -> list:
    present_types = [
        str(c.get("clause_type") or c.get("clause") or "").lower() for c in clauses
    ]
    missing = []
    for label, keywords in HIGH_SIGNAL_CATEGORIES:
        if not any(kw in t for t in present_types for kw in keywords):
            missing.append(label)
    return missing


def _load_report_clauses(document_id: str, tenant_id: str) -> list:
    """Same 3-tier fallback used by DocumentReviewView/AskLLMView:
    DB review_data -> local review JSON -> raw laccis.clauses rows."""
    clauses_raw = get_review_data(document_id)
    clauses = _normalize_review_clauses_list(clauses_raw) if clauses_raw is not None else []
    if not clauses:
        review_path = REVIEWS_DIR / f"{document_id}.json"
        if review_path.exists():
            try:
                with open(review_path, "r", encoding="utf-8") as f:
                    clauses = _normalize_review_clauses_list(json.load(f))
            except Exception as exc:
                logger.warning(f"[Report] Could not read local review JSON: {exc}")
    if not clauses:
        clauses = _clauses_fallback_from_db(document_id, tenant_id)
    return clauses


class DownloadReportView(APIView):
    """GET /documents/report/{id}/ — standalone risk & obligation summary PDF."""

    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, document_id: str):
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        current_user = resolve_request_user(request)
        doc = get_document(document_id, current_user["tenant_id"])
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        if current_user["role"] == "client" and doc["user_id"] != current_user["user_id"]:
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        clauses = _load_report_clauses(document_id, current_user["tenant_id"])
        if not clauses:
            return Response(
                {"error": "No clause data available yet for this document."},
                status=status.HTTP_404_NOT_FOUND,
            )

        risk_counts = {"High": 0, "Medium": 0, "Low": 0}
        for c in clauses:
            r = _normalize_risk(c.get("risk"))
            risk_counts[r] = risk_counts.get(r, 0) + 1
        obligation_rows = _build_obligation_summary(clauses)
        missing_terms = _find_missing_high_signal_terms(clauses)

        styles = getSampleStyleSheet()
        body = styles["BodyText"]
        body.fontSize = 9
        body.leading = 12

        header_style = TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
            ]
        )

        elements = [
            Paragraph("Risk &amp; Obligation Report", styles["Title"]),
            Paragraph(
                f"{doc['filename']} &middot; {doc.get('document_type', 'Contract')} &middot; "
                f"Generated {datetime.now().strftime('%d %b %Y %H:%M')}",
                styles["Normal"],
            ),
            Spacer(1, 16),
            Paragraph("Risk Overview", styles["Heading2"]),
        ]

        risk_table_data = [["Risk Level", "Clause Count"]] + [
            [level, str(risk_counts.get(level, 0))] for level in ("High", "Medium", "Low")
        ]
        risk_table = Table(risk_table_data, hAlign="LEFT")
        risk_table.setStyle(header_style)
        elements += [risk_table, Spacer(1, 16), Paragraph("Obligation Summary", styles["Heading2"])]

        ob_table_data = [["Clause Type", "Count", "Highest Risk", "Key Obligation"]]
        for g in obligation_rows:
            ob_table_data.append(
                [Paragraph(g["type"], body), str(g["count"]), g["highest_risk"], "Yes" if g["high_signal"] else ""]
            )
        ob_table = Table(ob_table_data, repeatRows=1, hAlign="LEFT")
        ob_table.setStyle(header_style)
        elements += [ob_table, Spacer(1, 16), Paragraph("Missing Key Terms", styles["Heading2"])]

        if missing_terms:
            elements.append(
                Paragraph(
                    f"<font color='#dc2626'><b>Not found in this contract:</b></font> "
                    f"{', '.join(missing_terms)}. Verify manually before finalizing.",
                    body,
                )
            )
        else:
            elements.append(
                Paragraph(
                    "All key obligation terms (termination, indemnification, liability, payment) were found.",
                    body,
                )
            )

        elements += [Spacer(1, 16), Paragraph("Clause Detail", styles["Heading2"])]
        detail_data = [["Clause Type", "Page", "Risk", "Similarity"]]
        for c in clauses:
            sim = c.get("similarity_score")
            detail_data.append(
                [
                    Paragraph(str(c.get("clause_type") or c.get("clause") or "Other"), body),
                    str(c.get("page_number") or ""),
                    _normalize_risk(c.get("risk")),
                    f"{sim:.2f}" if isinstance(sim, (int, float)) else "—",
                ]
            )
        detail_table = Table(detail_data, repeatRows=1, hAlign="LEFT")
        detail_table.setStyle(header_style)
        elements.append(detail_table)

        buffer = BytesIO()
        pdf_doc = SimpleDocTemplate(
            buffer, pagesize=A4, rightMargin=30, leftMargin=30, topMargin=40, bottomMargin=30
        )
        pdf_doc.build(elements)
        pdf_bytes = buffer.getvalue()
        buffer.close()

        base = doc["filename"]
        for ext in (".docx", ".pdf", ".txt", ".doc"):
            base = base.replace(ext, "")
        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="Report_{base}.pdf"'
        return response
