"""
laccis/views/templates.py — template CRUD endpoints.

Ported from `/api/templates/*` in the FastAPI source.
"""

import uuid
from pathlib import Path

from django.http import FileResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.activity_service import record_activity
from apps.laccis.services.identity_service import get_tenant_id, resolve_request_user
from apps.laccis.services.clause_service import list_template_clauses
from apps.laccis.services.document_service import (
    get_document,
    insert_template_document,
    list_templates,
    set_google_doc_id,
)
from apps.laccis.services.extraction_queue import schedule_extraction
from apps.laccis.services.sharing_service import get_latest_nda_template
from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.google_drive import GoogleDriveError, upload_to_google_docs
from apps.laccis.utils.logger import logger
from apps.laccis.utils.s3 import content_type_for, generate_presigned_get, get_object_bytes, put_object


class UploadTemplateView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Not authorized"}, status=status.HTTP_403_FORBIDDEN)

        uploaded = request.FILES.get("file")
        template_type = request.data.get("template_type")
        if not uploaded or not template_type:
            return Response(
                {"error": "file and template_type required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        content = uploaded.read()
        file_name = f"templates/template_{uuid.uuid4().hex[:8]}_{uploaded.name}"

        # S3 is the single source of truth — no local copy. Fail loudly on a
        # storage error instead of inserting a template that can never be
        # embedded (extraction reads the file from S3).
        s3_url = put_object(file_name, content)
        if not s3_url:
            logger.error(f"[Template] S3 storage failed for {file_name}; aborting upload")
            return Response(
                {"error": "We couldn't store the template right now. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        tmpl_id = f"tmpl-{uuid.uuid4().hex[:8]}"
        try:
            insert_template_document(
                tmpl_id=tmpl_id,
                filename=uploaded.name,
                template_type=template_type,
                user_id=current_user["user_id"],
                user_email=current_user.get("email", ""),
                user_role=current_user.get("role", "admin"),
                size=len(content),
                s3_key=file_name,
                s3_url=s3_url,
                file_path="",
                tenant_id=current_user["tenant_id"],
            )
        except Exception as exc:
            logger.error(f"[Template] DB insert failed: {exc}")
            return Response({"error": f"Database error: {exc}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        record_activity(
            current_user["user_id"], "admin",
            "Uploaded standard template", f"Type: {template_type}",
            current_user["tenant_id"],
        )
        schedule_extraction(file_name, tmpl_id, template_type, "legal", current_user["tenant_id"])

        return Response({"message": "Template uploaded and processing", "id": tmpl_id})


class TemplateAnalysisView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, template_id: str):
        rows = list_template_clauses(template_id, get_tenant_id(request))
        if not rows:
            # Surface a failed extraction so the UI shows an error instead of
            # polling 'processing' forever.
            tdoc = get_document(template_id)
            if tdoc and str(tdoc.get("status", "")).lower() == "failed":
                return Response({"clauses": [], "status": "failed"})
            return Response({"clauses": [], "status": "processing"})
        return Response({
            "clauses": [
                {
                    "clause_id": r[0],
                    "clause": r[1],
                    "content_id": r[2],
                    "content": r[3],
                    "page_number": r[4],
                }
                for r in rows
            ],
            "status": "complete",
        })


class DownloadTemplateView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, template_id: str):
        with laccis_cursor() as cur:
            cur.execute(
                "SELECT s3_key, file_path, filename, google_doc_id FROM laccis.documents WHERE id = %s",
                (template_id,),
            )
            row = cur.fetchone()
        if not row:
            return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)

        s3_key, file_path, filename, google_doc_id = row

        # No browser can render .docx inline (unlike PDF, which previews fine
        # via a direct presigned URL) — open it as a Google Doc instead so
        # "View" is an actual in-browser view, not a forced download. Cache
        # the converted doc so repeat views don't re-upload.
        if s3_key and s3_key.lower().endswith(".docx"):
            if google_doc_id:
                return Response({"download_url": f"https://docs.google.com/document/d/{google_doc_id}/edit"})
            file_bytes = get_object_bytes(s3_key)
            if file_bytes:
                try:
                    doc_id = upload_to_google_docs(file_bytes, filename)
                    set_google_doc_id(template_id, doc_id)
                    return Response({"download_url": f"https://docs.google.com/document/d/{doc_id}/edit"})
                except GoogleDriveError as exc:
                    logger.error(f"[Template] Google Docs conversion failed: {exc}")
                    # fall through to the presigned-URL path below

        if s3_key:
            m_type = "application/pdf"
            if s3_key.lower().endswith(".docx"):
                m_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            url = generate_presigned_get(s3_key, mime_type=m_type)
            if url:
                return Response({"download_url": url})

        fp = Path(file_path or "")
        if fp.exists():
            return FileResponse(
                open(fp, "rb"),
                as_attachment=False,
                filename=filename,
                content_type=content_type_for(filename),
            )
        return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)


class ListTemplatesView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        return Response({"templates": list_templates(get_tenant_id(request))})


class LatestNdaTemplateView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        tmpl = get_latest_nda_template(get_tenant_id(request))
        if not tmpl:
            return Response({"error": "NDA template not found"}, status=status.HTTP_404_NOT_FOUND)
        return Response(tmpl)
