"""
laccis/views/clients.py — client-user management endpoints.

These mirror the FastAPI `/api/clients/*` routes. Password generation is
preserved for backwards compatibility with the LACCIS frontend; the created
password is stored in `laccis.users.password_hash` as plain text (matching
the legacy behaviour). NiFo handles actual authentication — this row only
provides a stable LACCIS identity for activity logging.
"""

import secrets
import uuid
from datetime import datetime
from pathlib import Path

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
from apps.laccis.utils.s3 import delete_object



_EMAIL_TEMPLATE_PATH = (
    Path(__file__).resolve().parent.parent / 'templates' / 'laccis' / 'email_template.html'
)


def _build_welcome_email_html(name: str, email: str, password: str) -> str:
    """Render the LACCIS welcome email. Loads the styled template shipped
    with the app and substitutes the {CLIENT_*} placeholders, matching
    the standalone backend's behaviour."""
    from django.conf import settings as _s
    login_url = getattr(_s, 'LACCIS_LOGIN_URL', '') or 'https://nifo.theyellow.network/tools/laccis'
    if _EMAIL_TEMPLATE_PATH.exists():
        body = _EMAIL_TEMPLATE_PATH.read_text(encoding='utf-8')
        body = body.replace('{CLIENT_NAME}', name)
        body = body.replace('{CLIENT_EMAIL}', email)
        body = body.replace('{CLIENT_PASSWORD}', password)
        body = body.replace('{LOGIN_URL}', login_url)
        return body
    logger.warning(
        "[LACCIS] welcome email template missing at %s; using inline fallback",
        _EMAIL_TEMPLATE_PATH,
    )
    return (
        f"<html><body><h2>Welcome {name}</h2>"
        f"<p>Your LACCIS login password: {password}</p></body></html>"
    )


class CreateClientView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response(
                {"error": "Only admins and legal team members can create clients"},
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
                        "message": "Client already exists",
                        "already_exists": True,
                        "client": {
                            "id": existing[0],
                            "name": existing[1],
                            "email": existing[2],
                            "created_at": existing[3].isoformat() if existing[3] else None,
                        },
                    }, status=status.HTTP_200_OK)

                client_id = f"client-{uuid.uuid4().hex[:8]}"
                random_suffix = secrets.token_hex(3).upper()
                password = f"LACCIS-{random_suffix}"
                created_at = datetime.now()

                cur.execute(
                    """
                    INSERT INTO laccis.users
                        (id, name, email, password_hash, role, nda_accepted, created_at, tenant_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (client_id, name, email, password, "client", False, created_at,
                     current_user["tenant_id"]),
                )
        except Exception as exc:
            logger.error(f"create_client error: {exc}")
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
            logger.error(f"create_client LegalUser error: {exc}")

        email_body = _build_welcome_email_html(name, email, password)
        email_res = send_email(email, "Your LACCIS Login Credentials", email_body)

        return Response({
            "message": "Client created successfully",
            "client": {
                "id": client_id,
                "name": name,
                "email": email,
                "created_at": created_at.isoformat(),
            },
            "email_sent": email_res.get("success", False),
            "email_message": email_res.get("message", ""),
            "credentials": {"email": email, "password": password},
        })


class ListClientsView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        with laccis_cursor() as cur:
            if current_user["role"] in ("admin", "legal_team"):
                cur.execute(
                    """
                    SELECT id, name, email, created_at
                    FROM laccis.users
                    WHERE role = 'client' AND tenant_id = %s
                    ORDER BY created_at DESC NULLS LAST
                    """,
                    (current_user["tenant_id"],),
                )
            rows = cur.fetchall()

        clients = [
            {
                "id": r[0],
                "name": r[1],
                "email": r[2],
                "created_at": r[3].isoformat() if r[3] else None,
            }
            for r in rows
        ]
        return Response({"clients": clients})


class DeleteClientView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def delete(self, request, client_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        logger.info(f"[LACCIS] delete_client called for client_id={client_id!r}")
        try:
            with transaction.atomic():
                with laccis_cursor() as cur:
                    cur.execute(
                        "SELECT s3_key, file_path FROM laccis.documents WHERE user_id = %s",
                        (client_id,),
                    )
                    docs = cur.fetchall()

                    for s3_key, _file_path in docs:
                        if s3_key:
                            delete_object(s3_key)

                    cur.execute(
                        "DELETE FROM laccis.clauses WHERE document_id IN "
                        "(SELECT id FROM laccis.documents WHERE user_id = %s)",
                        (client_id,),
                    )
                    cur.execute("DELETE FROM laccis.documents WHERE user_id = %s", (client_id,))
                    cur.execute("DELETE FROM laccis.users WHERE id = %s", (client_id,))
                    deleted = cur.rowcount
                    logger.info(f"[LACCIS] delete_client user rows deleted={deleted} for id={client_id!r}")
                    if deleted == 0:
                        return Response(
                            {"error": "Client not found"},
                            status=status.HTTP_404_NOT_FOUND,
                        )

            logger.info(f"[LACCIS] delete_client committed for client_id={client_id!r}")
            return Response({"message": "Client and associated documents deleted successfully"})
        except Exception as exc:
            logger.error(f"delete_client error: {exc}")
            return Response({"error": "Database error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
