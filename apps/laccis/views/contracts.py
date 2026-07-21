"""
laccis/views/contracts.py — shared-contract endpoints plus the NDA mandate
toggles. Ported from `/api/contracts/*`.
"""

import os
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
from apps.laccis.services.document_service import get_document
from apps.laccis.services.document_service import UPLOADS_DIR
from apps.laccis.services.sharing_service import (
    get_latest_nda_template,
    get_user_nda_status,
    insert_shared_contract,
    list_all_shared,
    list_contracts_for_client,
    set_nda_acceptance,
    update_shared_contract_status,
)
from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.google_drive import GoogleDriveError, upload_to_google_docs
from apps.laccis.utils.logger import logger
from apps.laccis.utils.s3 import content_type_for, generate_presigned_get, get_object_bytes, put_object


class ShareWithClientView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        uploaded = request.FILES.get("file")
        if not uploaded:
            return Response({"error": "file is required"}, status=status.HTTP_400_BAD_REQUEST)

        client_id = request.data.get("client_id", "")
        message = request.data.get("message")
        document_type = request.data.get("document_type", "PDF")
        is_final = str(request.data.get("is_final", "false")).lower() == "true"

        content = uploaded.read()
        file_size = len(content)

        file_name = f"contracts/shared_{uuid.uuid4().hex[:6]}_{uploaded.name}"
        file_path = UPLOADS_DIR / file_name
        try:
            with open(file_path, "wb") as f:
                f.write(content)
        except Exception as exc:
            logger.warning(f"[Share] Local write failed: {exc}")

        s3_key = None
        s3_url = put_object(file_name, content)
        if s3_url:
            s3_key = file_name

        contract_id = f"sc-{uuid.uuid4().hex[:8]}"
        try:
            insert_shared_contract(
                contract_id=contract_id,
                filename=uploaded.name,
                shared_by=current_user["user_id"],
                shared_by_email=current_user.get("email", ""),
                client_id=client_id,
                message=message,
                document_type=document_type,
                is_finalized=is_final,
                size=file_size,
                s3_key=s3_key,
                file_path=str(file_path),
                tenant_id=current_user["tenant_id"],
            )
        except Exception as exc:
            logger.error(f"[Share] DB insert failed: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        record_activity(
            current_user["user_id"], client_id,
            "Shared contract", f"{document_type}: {uploaded.name}",
            current_user["tenant_id"],
        )
        return Response({"message": "Shared", "id": contract_id})


class ShareExistingDocumentView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        document_id = request.data.get("document_id", "")
        client_id = request.data.get("share_with") or request.data.get("client_id") or ""
        message = request.data.get("message")

        if not document_id:
            return Response({"error": "document_id is required"}, status=status.HTTP_400_BAD_REQUEST)
        if not client_id:
            return Response({"error": "client_id is required"}, status=status.HTTP_400_BAD_REQUEST)

        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)

        contract_id = f"sc-{uuid.uuid4().hex[:8]}"
        try:
            insert_shared_contract(
                contract_id=contract_id,
                filename=doc["filename"],
                shared_by=current_user["user_id"],
                shared_by_email=current_user.get("email", ""),
                client_id=client_id,
                message=message,
                document_type=doc.get("document_type") or "Others",
                is_finalized=bool(doc.get("is_finalized")),
                size=doc.get("size") or 0,
                s3_key=doc.get("s3_key"),
                file_path=doc.get("file_path"),
                tenant_id=current_user["tenant_id"],
            )
        except Exception as exc:
            logger.error(f"[Share Existing] DB insert failed: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        record_activity(
            current_user["user_id"], client_id,
            "Shared contract", f"{doc.get('document_type') or 'Others'}: {doc['filename']}",
            current_user["tenant_id"],
        )
        return Response({"message": "Shared", "id": contract_id})


class ContractsFromLegalView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        target_client_id = current_user["user_id"]
        client_id_param = request.query_params.get("client_id")
        if client_id_param and current_user["role"] in ("admin", "legal_team"):
            target_client_id = client_id_param

        contracts = list_contracts_for_client(target_client_id, current_user["tenant_id"])

        user_nda = get_user_nda_status(target_client_id)
        if user_nda:
            nda_template = get_latest_nda_template(current_user["tenant_id"])
            if nda_template:
                nda_status = "pending_mandate"
                if user_nda[0]:
                    nda_status = "accepted"
                elif user_nda[1]:
                    nda_status = "rejected"
                contracts.append({
                    "id": nda_template["id"],
                    "filename": nda_template["filename"],
                    "shared_at": nda_template["uploaded_at"],
                    "document_type": "NDA",
                    "shared_by": "Legal Team",
                    "shared_by_email": "legal@laccis.com",
                    "message": "Mandatory NDA required for portal access. Please review and approve.",
                    "status": nda_status,
                    "size": nda_template["size"],
                    "s3_key": nda_template["s3_key"],
                    "is_mandate": True,
                })

        contracts.sort(key=lambda c: c.get("shared_at") or "", reverse=True)
        return Response({"contracts": contracts})


class AllSharedContractsView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        contracts = list_all_shared(current_user["tenant_id"])
        return Response({"contracts": contracts})

class AcceptContractView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, contract_id: str):
        current_user = resolve_request_user(request)
        is_admin = current_user["role"] in ("admin", "legal_team")
        try:
            filename = update_shared_contract_status(
                contract_id, current_user["user_id"], "accepted", admin=is_admin
            )
        except Exception as exc:
            logger.error(f"[AcceptContract] Unexpected error for {contract_id}: {exc}", exc_info=True)
            return Response({"error": "Internal error"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        if not filename:
            if is_admin:
                return Response(
                    {"error": "Cannot confirm — client has not accepted yet."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
        action = "Confirmed deal" if is_admin else "Accepted contract"
        detail = f"Deal confirmed: {filename}" if is_admin else f"Accepted shared contract: {filename}"
        record_activity(
            current_user["user_id"], current_user["user_id"],
            action, detail,
            current_user["tenant_id"],
        )
        return Response({"message": "Confirmed" if is_admin else "Accepted"})


class RejectContractView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, contract_id: str):
        current_user = resolve_request_user(request)
        is_admin = current_user["role"] in ("admin", "legal_team")
        filename = update_shared_contract_status(
            contract_id, current_user["user_id"], "rejected", admin=is_admin
        )
        if not filename:
            return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
        record_activity(
            current_user["user_id"], current_user["user_id"],
            "Rejected contract", f"Rejected shared contract: {filename}",
            current_user["tenant_id"],
        )
        return Response({"message": "Rejected"})


class AcceptMandateNdaView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] != "client":
            return Response(
                {"error": "Only clients can accept mandate NDA"},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_nda_acceptance(current_user["user_id"], True)
        record_activity(
            current_user["user_id"], current_user["user_id"],
            "Approved Mandate NDA", "Client officially accepted the mandatory NDA.",
            current_user["tenant_id"],
        )
        return Response({"message": "Mandate NDA accepted successfully"})


class RejectMandateNdaView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request):
        current_user = resolve_request_user(request)
        if current_user["role"] != "client":
            return Response(
                {"error": "Only clients can reject mandate NDA"},
                status=status.HTTP_403_FORBIDDEN,
            )
        set_nda_acceptance(current_user["user_id"], False)
        record_activity(
            current_user["user_id"], current_user["user_id"],
            "Rejected Mandate NDA", "Client rejected the mandatory NDA.",
            current_user["tenant_id"],
        )
        return Response({"message": "Mandate NDA rejected"})


class DownloadSharedContractView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, contract_id: str):
        current_user = resolve_request_user(request)

        with laccis_cursor() as cur:
            cur.execute(
                "SELECT s3_key, client_id, file_path, filename FROM laccis.shared_contracts WHERE id = %s",
                (contract_id,),
            )
            res = cur.fetchone()
            if not res:
                cur.execute(
                    "SELECT s3_key, user_id, file_path, filename FROM laccis.documents WHERE id = %s",
                    (contract_id,),
                )
                res = cur.fetchone()
                if not res:
                    return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
            elif current_user["role"] == "client" and res[1] != current_user["user_id"]:
                return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        record_activity(
            current_user["user_id"], current_user["user_id"],
            "Downloaded contract", f"Downloaded: {res[3]}",
            current_user["tenant_id"],
        )

        s3_key = res[0]
        if s3_key:
            mime_type = "application/pdf" if s3_key.lower().endswith(".pdf") else "application/octet-stream"
            url = generate_presigned_get(s3_key, mime_type=mime_type)
            if url:
                return Response({"download_url": url})

        fp = Path(res[2] or "")
        if fp.exists():
            return FileResponse(
                open(fp, "rb"),
                as_attachment=False,
                filename=res[3],
                content_type=content_type_for(res[3]),
            )
        return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)


class ContractGoogleDocView(APIView):
    """Open a shared contract in Google Docs for collaborative editing."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, contract_id: str):
        current_user = resolve_request_user(request)

        with laccis_cursor() as cur:
            cur.execute(
                "SELECT s3_key, file_path, filename, client_id FROM laccis.shared_contracts WHERE id = %s",
                (contract_id,),
            )
            row = cur.fetchone()

        if not row:
            return Response({"error": "Contract not found"}, status=status.HTTP_404_NOT_FOUND)

        s3_key, file_path, filename, client_id = row

        if current_user["role"] == "client" and client_id != current_user["user_id"]:
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        # Get file bytes — try S3 first, fall back to local disk
        file_bytes = None
        if s3_key:
            file_bytes = get_object_bytes(s3_key)
        if not file_bytes and file_path and Path(file_path).exists():
            with open(file_path, "rb") as f:
                file_bytes = f.read()
        if not file_bytes:
            return Response(
                {"error": "File could not be retrieved from storage"},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            doc_id = upload_to_google_docs(file_bytes, filename)
        except GoogleDriveError as exc:
            logger.error(f"[ContractGoogleDoc] Drive upload failed: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        record_activity(
            current_user["user_id"], current_user["user_id"],
            "Opened contract in Google Docs", f"Contract: {filename}",
            current_user["tenant_id"],
        )
        return Response({"url": f"https://docs.google.com/document/d/{doc_id}/edit"})
