"""
laccis/views/redline.py — redlined .docx generation + Google Docs upload.

These endpoints build a Word document with track-changes markup from the
clause/edit/suggestion data in the DB. Ported from the FastAPI source. The
docx generation logic is preserved verbatim — the shared builder is defined
once as `_build_redline_docx()` so the three endpoints that need it
(`download`, `download-redline-docs`, `google-doc`, `send-redline`) share
the same code path.

python-docx is imported lazily so the Django app boots without it.
"""

from __future__ import annotations

import difflib
import os
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

from django.http import FileResponse
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.activity_service import record_activity
from apps.laccis.services.identity_service import get_tenant_id, resolve_request_user
from apps.laccis.services.clause_service import list_active_suggestions_raw
from apps.laccis.services.document_service import get_document, set_google_doc_id
from apps.laccis.services.sharing_service import insert_redline_shared_contract
from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.google_drive import GoogleDriveError, upload_to_google_docs
from apps.laccis.utils.logger import logger
from apps.laccis.utils.s3 import get_bucket_name, get_object_bytes, get_s3_client, put_object, _prefixed


# ── Shared redline DOCX builder ───────────────────────────────────────────────

def _fetch_clause_and_sug_rows(document_id: str, tenant_id: str = ""):
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT c.content_id, c.content, e.edited_clause, e.comment
            FROM laccis.clauses c
            LEFT JOIN laccis.edited_clauses e ON c.content_id = e.content_id
            WHERE c.document_id = %s AND c.tenant_id = %s
            ORDER BY c.page_number ASC, c.ctid ASC
            """,
            (document_id, tenant_id),
        )
        clause_rows = cur.fetchall()
    all_sugs = list_active_suggestions_raw(document_id, tenant_id)
    return clause_rows, all_sugs


def _build_redline_docx(clause_rows, all_sugs) -> str:
    """Build a redlined .docx from the given rows and return the local path."""
    import docx
    from docx.oxml import OxmlElement, parse_xml
    from docx.oxml.ns import qn
    from docx.opc.constants import CONTENT_TYPE, RELATIONSHIP_TYPE
    from docx.opc.packuri import PackURI
    from docx.opc.part import XmlPart

    document = docx.Document()
    comments_part = None
    if "comments" not in document.part.rels:
        try:
            comments_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:comments xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"></w:comments>'
            )
            comments_part = XmlPart(
                PackURI("/word/comments.xml"),
                CONTENT_TYPE.WML_COMMENTS,
                parse_xml(comments_xml.encode("utf-8")),
                document.part.package,
            )
            document.part.relate_to(comments_part, RELATIONSHIP_TYPE.COMMENTS)
        except Exception as exc:
            logger.warning(f"[Redline] comments part setup failed: {exc}")
    else:
        comments_part = document.part.rels["comments"].target_part

    comment_id_counter = 0
    tc_id_counter = 1

    sug_map: dict = {}
    for s in all_sugs:
        sug_map.setdefault(s[0], []).append(s)

    for idx, row in enumerate(clause_rows):
        cid, original, accepted_edited, comment = row
        p = document.add_paragraph()

        final_text = accepted_edited or original
        for s in sug_map.get(cid, []):
            # Apply pending suggestions ON TOP of accepted edits (already
            # baked into accepted_edited). Including 'accepted' here would
            # double-apply the same edit. Matches standalone main.py:2132.
            if s[5] == "pending":
                if s[1] == final_text:
                    final_text = s[2]
                elif s[1] in final_text:
                    final_text = final_text.replace(s[1], s[2], 1)
                elif s[1].strip() == final_text.strip():
                    final_text = s[2]

        if final_text == original:
            p.add_run(original)
        else:
            seq = difflib.SequenceMatcher(None, original, final_text)
            for opcode, i1, i2, j1, j2 in seq.get_opcodes():
                if opcode == "equal":
                    p.add_run(original[i1:i2])
                elif opcode in ("delete", "replace"):
                    del_elem = OxmlElement("w:del")
                    del_elem.set(qn("w:id"), str(tc_id_counter))
                    tc_id_counter += 1
                    del_elem.set(qn("w:author"), "TYN Legal Team")
                    del_elem.set(qn("w:date"), datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"))
                    r = OxmlElement("w:r")
                    dt = OxmlElement("w:delText")
                    dt.text = original[i1:i2]
                    if original[i1:i2].startswith(" ") or original[i1:i2].endswith(" "):
                        dt.set(qn("xml:space"), "preserve")
                    r.append(dt)
                    del_elem.append(r)
                    p._p.append(del_elem)

                if opcode in ("insert", "replace"):
                    ins = OxmlElement("w:ins")
                    ins.set(qn("w:id"), str(tc_id_counter))
                    tc_id_counter += 1
                    ins.set(qn("w:author"), "TYN Legal Team")
                    ins.set(qn("w:date"), datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ"))
                    r = OxmlElement("w:r")
                    t = OxmlElement("w:t")
                    t.text = final_text[j1:j2]
                    if final_text[j1:j2].startswith(" ") or final_text[j1:j2].endswith(" "):
                        t.set(qn("xml:space"), "preserve")
                    r.append(t)
                    ins.append(r)
                    p._p.append(ins)

        if comment and comments_part is not None:
            comment_id_str = str(comment_id_counter)
            comment_id_counter += 1

            comment_elem = OxmlElement("w:comment")
            comment_elem.set(qn("w:id"), comment_id_str)
            comment_elem.set(qn("w:author"), "TYN Legal Team")
            comment_elem.set(qn("w:date"), datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"))

            c_p = OxmlElement("w:p")
            c_r = OxmlElement("w:r")
            c_t = OxmlElement("w:t")
            c_t.text = comment
            c_r.append(c_t)
            c_p.append(c_r)
            comment_elem.append(c_p)
            comments_part.element.append(comment_elem)

            comment_start = OxmlElement("w:commentRangeStart")
            comment_start.set(qn("w:id"), comment_id_str)
            p._p.insert(0, comment_start)

            comment_end = OxmlElement("w:commentRangeEnd")
            comment_end.set(qn("w:id"), comment_id_str)
            p._p.append(comment_end)

            comment_ref_r = OxmlElement("w:r")
            comment_ref = OxmlElement("w:commentReference")
            comment_ref.set(qn("w:id"), comment_id_str)
            comment_ref_r.append(comment_ref)
            p._p.append(comment_ref_r)

        if idx < len(clause_rows) - 1:
            document.add_paragraph()

    fd, path = tempfile.mkstemp(suffix=".docx")
    os.close(fd)
    document.save(path)
    logger.info(f"[Redline] Saved docx at {path} size={os.path.getsize(path)}")
    return path


# ── Endpoints ─────────────────────────────────────────────────────────────────

class DownloadRedlineView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, document_id: str):
        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)

        clause_rows, all_sugs = _fetch_clause_and_sug_rows(document_id, get_tenant_id(request))
        if not clause_rows:
            return Response({"error": "No clauses found for this document"}, status=status.HTTP_404_NOT_FOUND)

        try:
            path = _build_redline_docx(clause_rows, all_sugs)
        except ImportError:
            return Response(
                {"error": "python-docx library not installed"},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except Exception as exc:
            logger.error(f"[Redline] Build failed: {exc}")
            return Response({"error": f"Failed to save document: {exc}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        _base = doc['filename']
        for _ext in ('.docx', '.pdf', '.txt', '.doc'):
            _base = _base.replace(_ext, '')
        download_filename = f"Redlined_{_base}.docx"
        response = FileResponse(
            open(path, "rb"),
            as_attachment=True,
            filename=download_filename,
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        # FileResponse keeps the file handle open; the OS will reclaim the temp
        # file on process exit. For an eager cleanup a Celery follow-up could
        # be added here.
        return response


class DownloadRedlineDocsView(APIView):
    """Generate redline DOCX, upload to Google Docs, return the doc URL."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)

        if doc.get("google_doc_id"):
            return Response({"url": f"https://docs.google.com/document/d/{doc['google_doc_id']}/edit"})

        clause_rows, all_sugs = _fetch_clause_and_sug_rows(document_id, get_tenant_id(request))
        return _upload_or_generate_gdoc(doc, clause_rows, all_sugs)


class OpenInGoogleDocsView(APIView):
    """Variant used by the legacy "Open in Google Docs" button."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)

        if doc.get("google_doc_id"):
            return Response({"url": f"https://docs.google.com/document/d/{doc['google_doc_id']}/edit"})

        clause_rows, all_sugs = _fetch_clause_and_sug_rows(document_id, get_tenant_id(request))
        return _upload_or_generate_gdoc(doc, clause_rows, all_sugs)


def _upload_or_generate_gdoc(doc: dict, clause_rows, all_sugs):
    """
    If the doc has no parsed clauses, upload the raw file from S3/local path
    to Google Docs. Otherwise build the redline DOCX first and upload that.
    """
    original_filename = doc["filename"]
    s3_key = doc.get("s3_key")
    file_path = doc.get("file_path")

    if not clause_rows:
        file_bytes = None
        if s3_key:
            file_bytes = get_object_bytes(s3_key)
        if not file_bytes and file_path and os.path.exists(file_path):
            with open(file_path, "rb") as f:
                file_bytes = f.read()
        if not file_bytes:
            return Response(
                {"error": "Original document file could not be found to upload to Google Docs."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            doc_id = upload_to_google_docs(file_bytes, original_filename)
        except GoogleDriveError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        set_google_doc_id(doc["id"], doc_id)
        return Response({"url": f"https://docs.google.com/document/d/{doc_id}/edit"})

    try:
        path = _build_redline_docx(clause_rows, all_sugs)
    except ImportError:
        return Response(
            {"error": "python-docx library not installed"},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    except Exception as exc:
        logger.error(f"[Redline] Build failed: {exc}")
        return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    try:
        with open(path, "rb") as f:
            file_bytes = f.read()
    finally:
        try:
            os.remove(path)
        except Exception:
            pass

    _gdoc_base = original_filename
    for _ext in ('.docx', '.pdf', '.txt', '.doc'):
        _gdoc_base = _gdoc_base.replace(_ext, '')
    googledoc_filename = f"Redlined_{_gdoc_base}"
    try:
        doc_id = upload_to_google_docs(file_bytes, googledoc_filename)
    except GoogleDriveError as exc:
        return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    set_google_doc_id(doc["id"], doc_id)
    return Response({"url": f"https://docs.google.com/document/d/{doc_id}/edit"})


class SendRedlineView(APIView):
    """Generate redline DOCX, upload to S3, record it in shared_contracts."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)

        clause_rows, all_sugs = _fetch_clause_and_sug_rows(document_id, current_user["tenant_id"])
        if not clause_rows:
            return Response(
                {"error": "No clauses found for this document"},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            path = _build_redline_docx(clause_rows, all_sugs)
        except Exception as exc:
            logger.error(f"[SendRedline] Build failed: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        _base2 = doc['filename']
        for _ext in ('.docx', '.pdf', '.txt', '.doc'):
            _base2 = _base2.replace(_ext, '')
        new_filename = f"Redlined_{_base2}.docx"
        s3_key = f"redlines/redline_{uuid.uuid4().hex[:8]}_{new_filename}"
        file_size = os.path.getsize(path)

        try:
            with open(path, "rb") as f:
                s3_url = put_object(s3_key, f.read(), content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            if not s3_url:
                return Response({"error": "S3 not configured — redline cannot be shared"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
            s3_key = _prefixed(s3_key)
        except Exception as exc:
            logger.error(f"[SendRedline] S3 upload failed: {exc}")
            return Response({"error": "Failed to upload redline to S3"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        contract_id = f"sc-{uuid.uuid4().hex[:8]}"
        try:
            insert_redline_shared_contract(
                contract_id=contract_id,
                filename=new_filename,
                shared_by=current_user["user_id"],
                shared_by_email=current_user.get("email", ""),
                client_id=doc["user_id"],
                message=f"Redlined version of {doc['filename']}",
                size=file_size,
                s3_key=s3_key,
                s3_url=s3_url,
                file_path=path,
                tenant_id=current_user["tenant_id"],
            )
        except Exception as exc:
            logger.error(f"[SendRedline] DB insert failed: {exc}")
            return Response({"error": "Failed to record shared contract"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        record_activity(
            current_user["user_id"], doc["user_id"],
            "Sent redline to client", new_filename,
            current_user["tenant_id"],
        )
        return Response({"message": "Redline sent to client successfully", "id": contract_id})
