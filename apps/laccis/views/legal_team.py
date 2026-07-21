"""
laccis/views/legal_team.py — legal-team member management endpoints.

Ported from `/api/legal/*` in the FastAPI source.
"""

import secrets
import uuid
from datetime import datetime

from django.db import transaction
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.identity_service import resolve_request_user
from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.email import send_email
from apps.laccis.utils.logger import logger



class CreateLegalTeamMemberView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response(
                {"error": "Only admins and legal team members can create legal team members"},
                status=status.HTTP_403_FORBIDDEN,
            )

        data = request.data or {}
        name = data.get("name")
        email = data.get("email")
        if not name or not email:
            return Response({"error": "name and email required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            with laccis_cursor() as cur:
                cur.execute(
                    "SELECT id, name, email, created_at FROM laccis.users WHERE email = %s",
                    (email,),
                )
                existing = cur.fetchone()
                if existing:
                    return Response({
                        "message": "Legal team member already exists",
                        "already_exists": True,
                        "member": {
                            "id": existing[0],
                            "name": existing[1],
                            "email": existing[2],
                            "created_at": existing[3].isoformat() if existing[3] else None,
                        },
                    }, status=status.HTTP_200_OK)

                member_id = f"legal-{uuid.uuid4().hex[:8]}"
                password = secrets.token_urlsafe(12)
                created_at = datetime.now()

                cur.execute(
                    """
                    INSERT INTO laccis.users
                        (id, name, email, password_hash, role, created_at, tenant_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (member_id, name, email, password, "legal_team", created_at,
                     current_user["tenant_id"]),
                )
        except Exception as exc:
            logger.error(f"create_legal_team_member error: {exc}")
            return Response({"error": f"Database error: {exc}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Create LegalUser so the person can actually log in to the standalone service.
        try:
            from apps.auth.models import LegalUser
            first, *_ = name.split(" ", 1)
            legal_user, created = LegalUser.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": first,
                    "enterprise_id": current_user.get("tenant_id") if str(current_user.get("tenant_id")).isdigit() else None,
                },
            )
            legal_user.set_password(password)
            legal_user.save(update_fields=["password"])
        except Exception as exc:
            logger.error(f"create_legal_team_member LegalUser error: {exc}")

        email_body = f"<html><body><h2>Welcome {name}</h2><p>Your login email: {email}</p><p>Password: {password}</p></body></html>"
        email_res = send_email(email, "LACCIS Legal Team Account", email_body)

        return Response({
            "message": "Legal team member created successfully",
            "member": {
                "id": member_id,
                "name": name,
                "email": email,
                "created_at": created_at.isoformat(),
            },
            "email_sent": email_res.get("success", False),
            "credentials": {"email": email, "password": password},
        })


class ListLegalTeamView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "client", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        with laccis_cursor() as cur:
            if current_user["role"] == "admin":
                cur.execute(
                    "SELECT id, name, email, created_at FROM laccis.users WHERE role = 'legal_team' AND tenant_id = %s",
                    (current_user["tenant_id"],),
                )
                rows = cur.fetchall()
                members = [
                    {
                        "id": r[0],
                        "name": r[1],
                        "email": r[2],
                        "created_at": r[3].isoformat() if r[3] else None,
                    }
                    for r in rows
                ]
            else:
                cur.execute(
                    "SELECT id, name, email FROM laccis.users WHERE role IN ('legal_team', 'admin') AND tenant_id = %s",
                    (current_user["tenant_id"],),
                )
                rows = cur.fetchall()
                members = [{"id": r[0], "name": r[1], "email": r[2]} for r in rows]
        return Response({"members": members})


class DeleteLegalTeamMemberView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def delete(self, request, member_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] != "admin":
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        try:
            with transaction.atomic():
                with laccis_cursor() as cur:
                    cur.execute(
                        "DELETE FROM laccis.users WHERE id = %s AND role = 'legal_team'",
                        (member_id,),
                    )
                    if cur.rowcount == 0:
                        return Response(
                            {"error": "Member not found"},
                            status=status.HTTP_404_NOT_FOUND,
                        )
            return Response({"message": "Legal team member deleted successfully"})
        except Exception as exc:
            logger.error(f"delete_legal_team_member error: {exc}")
            return Response({"error": "Database error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
