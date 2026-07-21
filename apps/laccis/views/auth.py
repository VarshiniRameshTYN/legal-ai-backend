"""
laccis/views/auth.py — identity endpoints.

LACCIS's own login / signup is gone. NiFo JWT auth lands us here with a
valid `request.user`; we look up / auto-create the matching row in
`laccis.users` and return it.

Legacy `/api/auth/login` returns 410 Gone to match the FastAPI behaviour so
old clients get a clear deprecation error instead of a silent 404.
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.identity_service import resolve_request_user


class MeView(APIView):
    """GET /auth/me — returns the caller's LACCIS identity."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        user = resolve_request_user(request)
        return Response({
            "user": {
                "id": user.get("user_id") or user.get("id") or "",
                "name": user.get("name", ""),
                "email": user.get("email", ""),
                "role": user.get("role", ""),
                "nda_accepted": user.get("nda_accepted", False),
            }
        })


class LegacyLoginView(APIView):
    """POST /api/auth/login — 410 Gone. NIFO is the sole auth authority."""
    permission_classes = []
    authentication_classes = []

    def post(self, request):
        return Response(
            {"error": "LACCIS uses central NIFO login only. Please access this tool from NIFO."},
            status=status.HTTP_410_GONE,
        )
