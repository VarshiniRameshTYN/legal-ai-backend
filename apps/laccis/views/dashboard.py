"""
laccis/views/dashboard.py — lightweight aggregates for the admin/legal-team
dashboard. Demo-scope: a risk heat map built by re-counting the risk level
already stored on each clause in `laccis.document_reviews.review_data`,
grouped by document type. No new scoring/ML work — same risk values the
review screen already shows.
"""

from __future__ import annotations

import json

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.clause_service import list_review_data_with_document_type
from apps.laccis.services.identity_service import resolve_request_user

RISK_LEVELS = ["High", "Medium", "Low"]


def _normalize_risk(value) -> str:
    v = str(value or "").strip()
    return f"{v[:1].upper()}{v[1:].lower()}" if v else "High"


class RiskHeatmapView(APIView):
    """GET /documents/risk-heatmap/ — risk-level counts per document type."""

    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        rows = list_review_data_with_document_type(current_user["tenant_id"])
        grid: dict = {}
        for document_type, review_data in rows:
            if isinstance(review_data, str):
                try:
                    review_data = json.loads(review_data)
                except json.JSONDecodeError:
                    continue
            if not isinstance(review_data, list):
                continue
            label = document_type or "Other"
            counts = grid.setdefault(label, {level: 0 for level in RISK_LEVELS})
            for clause in review_data:
                if not isinstance(clause, dict):
                    continue
                risk = _normalize_risk(clause.get("risk"))
                if risk in counts:
                    counts[risk] += 1

        heatmap = [
            {"document_type": label, **counts}
            for label, counts in sorted(
                grid.items(), key=lambda kv: -sum(kv[1].values())
            )
        ]
        return Response({"heatmap": heatmap, "risk_levels": RISK_LEVELS})
