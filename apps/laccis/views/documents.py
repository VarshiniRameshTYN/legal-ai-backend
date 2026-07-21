"""
laccis/views/documents.py — document upload / listing / lifecycle endpoints.

Ported from the `/api/documents/*` and `/api/documents/approve|reject|
finalize|stats|list|reprocess` routes in the FastAPI source.

BackgroundTasks isn't available in DRF. Upload endpoints queue extraction
onto the shared in-process executor so HTTP requests can return promptly.
This remains a bridge until a durable job queue is wired in.
"""

from __future__ import annotations

import difflib
import json
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from django.http import FileResponse
from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.activity_service import record_activity
from apps.laccis.services.identity_service import resolve_request_user
from apps.laccis.services.clause_service import list_clauses_for_document
from apps.laccis.services.document_service import (
    clear_clauses_and_review,
    count_and_total_size,
    fetch_admin_ids,
    fetch_email_for_user,
    get_document,
    insert_document,
    list_documents_for,
    purge_local_artifacts,
    set_google_doc_id,
    set_status,
    toggle_finalize,
    trigger_extraction,
)
from apps.laccis.services.extraction_queue import schedule_extraction
from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.email import send_email
from apps.laccis.utils.logger import logger
from apps.laccis.utils.s3 import (
    content_type_for,
    generate_presigned_get,
    get_bucket_name,
    get_object_bytes,
    put_object,
)


class UploadDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        current_user = resolve_request_user(request)
        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"error": "file is required"}, status=status.HTTP_400_BAD_REQUEST)

        # UploadArea.tsx sends this as a URL query param, not a form field —
        # request.data is body-only in DRF, so the query string has to be
        # checked explicitly or the user's dropdown choice is silently
        # ignored and this always falls through to "Others".
        document_type = request.data.get("document_type") or request.query_params.get("document_type", "Others")
        shared_with = request.data.get("shared_with")
        is_final = str(request.data.get("is_final", "false")).lower() == "true"
        original_contract_id = (request.data.get("original_contract_id") or "").strip()

        logger.info(f"User {current_user['user_id']} uploading {document_type}")

        doc_status = "pending" if document_type.startswith("NDA") else "uploaded"
        doc_uuid = f"doc-{uuid.uuid4().hex[:8]}"
        file_name = f"documents/{doc_uuid}_{uploaded.name}"

        content = uploaded.read()

        # S3 is the single source of truth — no local-disk copy is kept.
        # Extraction and downloads both read straight from S3.
        s3_url = put_object(file_name, content)
        if not s3_url:
            # Aborting here (instead of inserting an "uploaded" doc that then
            # silently skips extraction) prevents a false success and a document
            # that can never be analyzed or retrieved.
            logger.error(f"[Upload] S3 storage failed for {file_name}; aborting upload")
            return Response(
                {"error": "We couldn't store your file right now. Please try again."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        final_shared_with = list(shared_with) if isinstance(shared_with, list) else (
            [shared_with] if shared_with else []
        )

        if current_user["role"] == "client":
            try:
                for admin_id in fetch_admin_ids(current_user["tenant_id"]):
                    if admin_id not in final_shared_with:
                        final_shared_with.append(admin_id)
            except Exception as exc:
                logger.error(f"[Upload] Admin lookup failed: {exc}")

        is_client = current_user["role"] not in ("admin", "legal_team")

        new_doc = {
            "id": doc_uuid,
            "filename": uploaded.name,
            "document_type": document_type,
            "user_id": current_user["user_id"],
            "user_email": current_user["email"],
            "user_role": current_user["role"],
            "size": len(content),
            "status": doc_status,
            "shared_with": final_shared_with,
            "uploaded_at": datetime.now(),
            "file_path": "",
            "s3_url": s3_url,
            "s3_key": file_name if s3_url else None,
            "is_finalized": (is_final if not is_client else False),
            "client_marked_final": (is_final if is_client else False),
            "tenant_id": current_user["tenant_id"],
        }

        try:
            insert_document(new_doc)
        except Exception as exc:
            logger.error(f"[Upload] Insert failed: {exc}")
            return Response({"error": "Failed to save metadata"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        record_activity(
            current_user["user_id"],
            current_user["user_id"] if current_user["role"] == "client" else (shared_with or "admin"),
            "Uploaded document",
            f"Document: {uploaded.name} ({document_type})",
            current_user["tenant_id"],
        )

        # Documents uploaded here are always client contracts for review.
        # Legal templates go through /api/templates/ (UploadTemplateView) not here.
        source = "client"
        is_strictly_final = "Final" in document_type or is_final
        # Only skip extraction for legal-generated redlines (they are outputs of the
        # review pipeline, not inputs). Client-uploaded redlines must be extracted so
        # the legal team can review the client's changes in the clause review page.
        is_legal_redline = (is_redlined := "Redlined" in document_type or "(Redlined)" in document_type) and current_user["role"] in ("admin", "legal_team")

        ran_inline = False
        if s3_url:
            if is_strictly_final:
                logger.info(f"[SKIP] Extraction skipped for Final document: {file_name}")
            elif is_legal_redline:
                logger.info(f"[SKIP] Extraction skipped for legal-generated Redline: {file_name}")
            else:
                # Small docs extract INLINE so the clauses are ready by the time
                # the review page loads — no status-polling loop needed. Large
                # docs still go async (inline would risk an HTTP timeout).
                # trigger_extraction sets the terminal status (uploaded/failed).
                SYNC_EXTRACTION_MAX_BYTES = 3 * 1024 * 1024  # ~3 MB
                if len(content) <= SYNC_EXTRACTION_MAX_BYTES:
                    trigger_extraction(
                        file_name, doc_uuid, document_type, source,
                        current_user["tenant_id"],
                        original_contract_id=original_contract_id,
                    )
                    ran_inline = True
                else:
                    schedule_extraction(
                        file_name, doc_uuid, document_type, source,
                        current_user["tenant_id"],
                        original_contract_id=original_contract_id,
                    )

        # For the inline path extraction has already finished by now, so surface
        # its real terminal status (uploaded / failed) instead of the optimistic
        # pre-extraction status. The upload UI can then show "Analyzed" or "Failed"
        # only once processing has actually completed.
        response_status = doc_status
        if ran_inline:
            fresh = get_document(doc_uuid, current_user["tenant_id"])
            if fresh and fresh.get("status"):
                response_status = fresh["status"]

        return Response({
            "message": "Document uploaded and processed" if ran_inline else "Document uploaded and queued for extraction",
            "document": {
                **new_doc,
                "status": response_status,
                "uploaded_at": new_doc["uploaded_at"].isoformat(),
            },
        })


class DocumentAnalysisView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, document_id: str):
        current_user = resolve_request_user(request)
        doc = get_document(document_id)
        if not doc:
            return Response({"error": f"Document {document_id} not found"}, status=status.HTTP_404_NOT_FOUND)

        clause_rows = list_clauses_for_document(document_id, current_user["tenant_id"])
        if not clause_rows:
            # Surface a failed extraction so the UI shows an error instead of
            # polling 'processing' forever.
            if str(doc.get("status", "")).lower() == "failed":
                return Response({"document": doc, "clauses": [], "status": "failed"})
            return Response({"document": doc, "clauses": [], "status": "processing"})

        clauses_data = []
        for r in clause_rows:
            orig_content = r[3]
            edited_content = r[5]
            html_diff = None

            if edited_content and edited_content != orig_content:
                seq = difflib.SequenceMatcher(None, orig_content, edited_content)
                out = []
                for opcode, i1, i2, j1, j2 in seq.get_opcodes():
                    if opcode == "equal":
                        out.append(orig_content[i1:i2])
                    elif opcode == "delete":
                        out.append(f"<del style='color:red; text-decoration:line-through'>{orig_content[i1:i2]}</del>")
                    elif opcode == "insert":
                        out.append(f"<ins style='color:red; text-decoration:underline'>{edited_content[j1:j2]}</ins>")
                    elif opcode == "replace":
                        out.append(f"<del style='color:red; text-decoration:line-through'>{orig_content[i1:i2]}</del>")
                        out.append(f"<ins style='color:red; text-decoration:underline'>{edited_content[j1:j2]}</ins>")
                html_diff = "".join(out).replace("\n", "<br/>")

            clauses_data.append({
                "clause_id": r[0],
                "clause": r[1],
                "content_id": r[2],
                "content": orig_content,
                "page_number": r[4],
                "edited_content": edited_content,
                "comment": r[6],
                "html_diff": html_diff,
            })

        return Response({"document": doc, "clauses": clauses_data, "status": "complete"})


class DownloadDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, document_id: str):
        with laccis_cursor() as cur:
            if document_id.startswith("sc-"):
                cur.execute("SELECT s3_key, file_path, filename FROM laccis.shared_contracts WHERE id = %s", (document_id,))
            else:
                cur.execute("SELECT s3_key, file_path, filename FROM laccis.documents WHERE id = %s", (document_id,))
            row = cur.fetchone()

        if not row:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        s3_key, file_path, filename = row
        if not s3_key:
            fp = Path(file_path or "")
            if fp.exists():
                return FileResponse(
                    open(fp, "rb"),
                    as_attachment=False,
                    filename=filename,
                    content_type=content_type_for(filename),
                )
            return Response({"error": "File not on S3"}, status=status.HTTP_400_BAD_REQUEST)

        mime_type = content_type_for(s3_key)
        url = generate_presigned_get(s3_key, mime_type=mime_type)
        if not url:
            fp = Path(file_path or "")
            if fp.exists():
                return FileResponse(
                    open(fp, "rb"),
                    as_attachment=False,
                    filename=filename,
                    content_type=content_type_for(filename),
                )
            return Response({"error": "S3 error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        return Response({"download_url": url})


class ApproveDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        set_status(document_id, "approved", by_user=current_user["user_id"])
        record_activity(
            current_user["user_id"], doc["user_id"],
            "Approved document", f"Document: {doc['filename']}",
            current_user["tenant_id"],
        )
        user_email = fetch_email_for_user(doc["user_id"])
        if user_email:
            send_email(
                user_email,
                f"{doc['document_type']} Approved",
                f"<html><body><p>{doc['filename']} approved!</p></body></html>",
            )
        return Response({"message": "Document approved"})


class RejectDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        set_status(document_id, "rejected", by_user=current_user["user_id"])
        # Rejected docs are terminal — drop the local upload cache.
        # S3 + Postgres remain untouched.
        purge_local_artifacts(doc)
        record_activity(
            current_user["user_id"], doc["user_id"],
            "Rejected document", f"Document: {doc['filename']}",
            current_user["tenant_id"],
        )
        user_email = fetch_email_for_user(doc["user_id"])
        if user_email:
            send_email(
                user_email,
                f"{doc['document_type']} Update",
                f"<html><body><p>{doc['filename']} rejected.</p></body></html>",
            )
        return Response({"message": "Document rejected"})


class ListDocumentsView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)

        if current_user["role"] in ("admin", "legal_team"):
            docs = list_documents_for("admin", current_user["user_id"], current_user["tenant_id"])
        else:
            docs = list_documents_for(current_user["role"], current_user["user_id"], current_user["tenant_id"])

        return Response({"documents": docs})


class FinalizeDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] == "client":
            # Clients may only finalize their own documents
            with laccis_cursor() as cur:
                if document_id.startswith("sc-"):
                    cur.execute(
                        "SELECT client_id FROM laccis.shared_contracts WHERE id = %s",
                        (document_id,),
                    )
                else:
                    cur.execute(
                        "SELECT user_id FROM laccis.documents WHERE id = %s",
                        (document_id,),
                    )
                row = cur.fetchone()
            if not row:
                return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
            if row[0] != current_user["user_id"]:
                return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        elif current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)
        result = toggle_finalize(document_id)
        if not result:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        status_text = "Finalized" if result["is_finalized"] else "Un-finalized"
        # When a document transitions INTO the finalized state, drop its local
        # working copy. Un-finalize doesn't restore the file — re-extraction
        # (if needed) will pull from S3 on demand.
        if result["is_finalized"]:
            doc_for_cleanup = get_document(document_id)
            if doc_for_cleanup:
                purge_local_artifacts(doc_for_cleanup)
        record_activity(
            current_user["user_id"], result["doc_client_id"],
            f"{status_text} document", f"Document: {result['filename']}",
            current_user["tenant_id"],
        )
        return Response({
            "message": f"Document {status_text.lower()} successfully",
            "is_finalized": result["is_finalized"],
        })


class DocumentStatsView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        stats = count_and_total_size(current_user["tenant_id"])

        with laccis_cursor() as cur:
            cur.execute(
                """
                SELECT COUNT(*)
                FROM laccis.users
                WHERE role = 'client' AND tenant_id = %s
                """,
                (current_user["tenant_id"],),
            )
            total_clients = cur.fetchone()[0]

            cur.execute(
                """
                SELECT COUNT(*)
                FROM laccis.documents
                WHERE tenant_id = %s
                  AND status IN ('pending', 'uploaded')
                """,
                (current_user["tenant_id"],),
            )
            pending_reviews = cur.fetchone()[0]

        return Response({
            **stats,
            "total_clients": total_clients,
            "pending_reviews": pending_reviews,
        })

class ReprocessDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        with laccis_cursor() as cur:
            cur.execute(
                "SELECT s3_key, document_type, user_role FROM laccis.documents WHERE id = %s",
                (document_id,),
            )
            row = cur.fetchone()
        if not row:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)

        s3_key, document_type, user_role = row
        if not s3_key:
            return Response(
                {"error": "No s3_key for this document – cannot reprocess"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # All documents in laccis.documents are client contracts — templates use UploadTemplateView.
        source = "client"

        try:
            clear_clauses_and_review(document_id)
        except Exception as exc:
            logger.error(f"[Reprocess] Cleanup failed: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        # Extraction reads the file straight from S3, so no local pre-download.
        trigger_extraction(s3_key, document_id, document_type, source, current_user["tenant_id"])
        return Response({"message": "Reprocessing started", "document_id": document_id})
