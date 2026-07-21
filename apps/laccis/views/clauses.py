"""
laccis/views/clauses.py — per-clause edit / comment / suggestion endpoints
plus the main `GET /documents/review/{id}` payload builder and the LLM
assistant endpoints.

Ported 1:1 from the FastAPI source; the heavy diff/markup logic mirrors the
behaviour of the original `get_document_review` endpoint to keep the React
frontend happy.
"""

import difflib
import json
import re
from pathlib import Path

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.identity_service import get_tenant_id, resolve_request_user
from apps.laccis.services.clause_service import (
    apply_suggestion_to_edits,
    create_clause_comment,
    create_suggestion,
    delete_clause_comment,
    get_clause,
    get_edited_text,
    get_review_data,
    list_clause_comments_for_document,
    list_clauses_for_document,
    list_suggestions_for_document,
    set_clause_approval,
    set_suggestion_status,
    upsert_comment,
    upsert_edit,
    get_suggestion,
)
from apps.laccis.services.document_service import REVIEWS_DIR, get_document, set_google_doc_id
from apps.laccis.utils.logger import logger


# ── Edit / Comment / Clause action ────────────────────────────────────────────

class EditClauseView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        data = request.data or {}
        content_id = data.get("content_id")
        edited_content = data.get("edited_content")
        if not content_id:
            return Response({"error": "content_id required"}, status=status.HTTP_400_BAD_REQUEST)

        original = get_clause(content_id)
        if original is None:
            return Response({"error": "Clause not found"}, status=status.HTTP_404_NOT_FOUND)

        upsert_edit(content_id, original, edited_content)
        return Response({"message": "Edit saved successfully"})


class CommentClauseView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        data = request.data or {}
        content_id = data.get("content_id")
        comment = data.get("comment")
        if not content_id:
            return Response({"error": "content_id required"}, status=status.HTTP_400_BAD_REQUEST)

        original = get_clause(content_id)
        if original is None:
            return Response({"error": "Clause not found"}, status=status.HTTP_404_NOT_FOUND)

        upsert_comment(content_id, original, comment)
        # The original clears google_doc_id so a fresh redline is regenerated next time.
        set_google_doc_id(document_id, None)
        return Response({"message": "Comment saved successfully"})


class CreateClauseCommentView(APIView):
    """Append a comment to a clause's conversation thread.

    Visible to all roles; the legal team and clients can both contribute, so a
    rejected suggestion can be discussed before the proposer revises.
    """
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        data = request.data or {}
        content_id = data.get("content_id")
        text = (data.get("text") or "").strip()
        if not content_id:
            return Response({"error": "content_id required"}, status=status.HTTP_400_BAD_REQUEST)
        if not text:
            return Response({"error": "text required"}, status=status.HTTP_400_BAD_REQUEST)

        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        if current_user["role"] == "client" and doc["user_id"] != current_user["user_id"]:
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        author = data.get("author") or current_user.get("name") or current_user.get("email") or "User"
        comment = create_clause_comment(
            document_id=document_id,
            content_id=content_id,
            author=str(author),
            author_id=str(current_user.get("user_id") or ""),
            text=text,
            tenant_id=current_user["tenant_id"],
        )
        return Response({"comment": comment})


class DeleteClauseCommentView(APIView):
    """Delete a comment. Only the author may delete their own comment."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def delete(self, request, document_id: str, comment_id: str):
        current_user = resolve_request_user(request)
        author_id = str(current_user.get("user_id") or "")
        if not author_id:
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        deleted = delete_clause_comment(comment_id, author_id)
        if not deleted:
            return Response(
                {"error": "Comment not found or not owned by current user"},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"message": "Comment deleted", "comment_id": comment_id})


class ClauseActionView(APIView):
    """accept / reject an entire clause."""
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        data = request.data or {}
        content_id = data.get("content_id")
        action = data.get("action")
        if action not in ("accept", "reject"):
            return Response(
                {"error": "action must be 'accept' or 'reject'"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        if current_user["role"] == "client" and doc["user_id"] != current_user["user_id"]:
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        new_status = "accepted" if action == "accept" else "rejected"
        ok = set_clause_approval(content_id, new_status)
        set_google_doc_id(document_id, None)
        if not ok:
            return Response({"error": "Clause not found in database"}, status=status.HTTP_404_NOT_FOUND)
        return Response({"message": f"Clause {action}ed", "content_id": content_id})


# ── Suggestion (track-changes) endpoints ──────────────────────────────────────

class CreateSuggestionView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        data = request.data or {}
        content_id = data.get("content_id")
        original_text = data.get("original_text", "")
        suggested_text = data.get("suggested_text", "")
        author = data.get("author") or "TYN Legal Team"

        if not content_id:
            return Response({"error": "content_id required"}, status=status.HTTP_400_BAD_REQUEST)

        result = create_suggestion(
            document_id=document_id,
            content_id=content_id,
            original_text=original_text,
            suggested_text=suggested_text,
            author=author,
            tenant_id=current_user["tenant_id"],
        )
        if not result:
            return Response(
                {"error": "Clause not found in this document"},
                status=status.HTTP_404_NOT_FOUND,
            )
        set_google_doc_id(document_id, None)
        return Response({
            "message": "Suggestion created",
            "suggestion_id": result["suggestion_id"],
            "change_type": result["change_type"],
        })


class SuggestionActionView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        if current_user["role"] not in ("admin", "legal_team"):
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        data = request.data or {}
        sug_id = data.get("suggestion_id")
        action = data.get("action")
        if action not in ("accept", "reject"):
            return Response(
                {"error": "action must be 'accept' or 'reject'"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        sug_row = get_suggestion(sug_id, document_id)
        if not sug_row:
            return Response({"error": "Suggestion not found"}, status=status.HTTP_404_NOT_FOUND)

        _id, cid, orig_txt, sug_txt, old_status = sug_row
        if old_status != "pending":
            return Response(
                {"error": f"Suggestion is already {old_status}"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        new_status = "accepted" if action == "accept" else "rejected"
        reject_reason = None
        if action == "reject":
            raw_reason = data.get("reason")
            if raw_reason is not None:
                reject_reason = str(raw_reason).strip() or None
        set_suggestion_status(sug_id, new_status, reason=reject_reason)

        if action == "accept":
            current_text = get_edited_text(cid)
            if current_text is None:
                current_text = get_clause(cid) or ""

            if orig_txt:
                updated_content = current_text.replace(orig_txt, sug_txt, 1)
                if updated_content == current_text and orig_txt != sug_txt:
                    updated_content = sug_txt
            else:
                updated_content = current_text + sug_txt

            apply_suggestion_to_edits(cid, updated_content)

        set_google_doc_id(document_id, None)
        return Response({"message": f"Suggestion {action}ed", "suggestion_id": sug_id})


# ── GET /documents/review/{id} — the big one ──────────────────────────────────

def _granular_diff(a: str, b: str) -> str:
    a_words = re.split(r"(\s+)", a)
    b_words = re.split(r"(\s+)", b)
    seq = difflib.SequenceMatcher(None, a_words, b_words)
    out = []
    for opcode, i1, i2, j1, j2 in seq.get_opcodes():
        a_seg = "".join(a_words[i1:i2])
        b_seg = "".join(b_words[j1:j2])
        if opcode == "equal":
            out.append(a_seg)
        elif opcode == "delete":
            out.append(f"<del class='tc-del' style='color:#dc2626; text-decoration:line-through; background-color:#fee2e2'>{a_seg}</del>")
        elif opcode == "insert":
            out.append(f"<ins class='tc-ins' style='color:#16a34a; text-decoration:underline; background-color:#dcfce7'>{b_seg}</ins>")
        elif opcode == "replace":
            out.append(f"<del class='tc-del' style='color:#dc2626; text-decoration:line-through; background-color:#fee2e2'>{a_seg}</del>")
            out.append(f"<ins class='tc-ins' style='color:#16a34a; text-decoration:underline; background-color:#dcfce7'>{b_seg}</ins>")
    return "".join(out).replace("\n", "<br/>")


def _simple_html_diff(orig_content: str, edited_content: str) -> str:
    seq = difflib.SequenceMatcher(None, orig_content, edited_content)
    out = []
    for opcode, i1, i2, j1, j2 in seq.get_opcodes():
        if opcode == "equal":
            out.append(orig_content[i1:i2])
        elif opcode == "delete":
            out.append(f"<del style='color:#dc2626; text-decoration:line-through'>{orig_content[i1:i2]}</del>")
        elif opcode == "insert":
            out.append(f"<ins style='color:#16a34a; text-decoration:underline'>{edited_content[j1:j2]}</ins>")
        elif opcode == "replace":
            out.append(f"<del style='color:#dc2626; text-decoration:line-through'>{orig_content[i1:i2]}</del>")
            out.append(f"<ins style='color:#16a34a; text-decoration:underline'>{edited_content[j1:j2]}</ins>")
    return "".join(out).replace("\n", "<br/>")


def _clauses_fallback_from_db(document_id: str, tenant_id: str = "") -> list:
    """
    Build clause dicts from laccis.clauses when document_reviews / local JSON
    are missing — mirrors DocumentReviewView GET fallback so Ask LLM works
    for documents that were never written to document_reviews.
    """
    raw_clauses = list_clauses_for_document(document_id, tenant_id)
    if not raw_clauses:
        return []

    sug_rows = list_suggestions_for_document(document_id, include_all=True, tenant_id=tenant_id)
    sug_map_fb: dict = {}
    for srow in sug_rows:
        sug_map_fb.setdefault(srow[1], []).append({
            "id": srow[0],
            "change_type": srow[2],
            "original_text": srow[3],
            "suggested_text": srow[4],
            "author": srow[5],
            "timestamp": srow[6].isoformat() if srow[6] else None,
            "status": srow[7],
            "reject_reason": srow[8] if len(srow) > 8 else None,
        })

    cmt_rows_fb = list_clause_comments_for_document(document_id, tenant_id)
    cmt_map_fb: dict = {}
    for crow in cmt_rows_fb:
        cmt_map_fb.setdefault(crow[1], []).append({
            "id": crow[0],
            "author": crow[2],
            "author_id": crow[3],
            "text": crow[4],
            "timestamp": crow[5].isoformat() if crow[5] else None,
        })

    clauses_fallback = []
    for r in raw_clauses:
        orig_content = r[3]
        edited_content = r[5]
        html_diff = None
        if edited_content and edited_content != orig_content:
            html_diff = _simple_html_diff(orig_content, edited_content)

        cid_fb = r[2]
        clauses_fallback.append({
            "clause_id": r[0],
            "clause_type": r[1],
            "content_id": cid_fb,
            "content": orig_content,
            "page_number": r[4],
            "risk": "High",
            "similarity_score": None,
            "matched_clause": None,
            "llm_reasoning": None,
            "status": r[7] or "pending",
            "edited_content": edited_content,
            "comment": r[6],
            "html_diff": html_diff,
            "suggestions": sug_map_fb.get(cid_fb, []),
            "comments": cmt_map_fb.get(cid_fb, []),
        })
    return clauses_fallback


class DocumentReviewView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, document_id: str):
        current_user = resolve_request_user(request)
        doc = get_document(document_id)
        if not doc:
            return Response({"error": "Not found"}, status=status.HTTP_404_NOT_FOUND)
        if current_user["role"] == "client" and doc["user_id"] != current_user["user_id"]:
            return Response({"error": "Forbidden"}, status=status.HTTP_403_FORBIDDEN)

        clauses_raw = get_review_data(document_id)
        clauses = _normalize_review_clauses_list(clauses_raw) if clauses_raw is not None else None
        if not clauses:
            review_path = REVIEWS_DIR / f"{document_id}.json"
            if review_path.exists():
                try:
                    with open(review_path, "r", encoding="utf-8") as f:
                        clauses = _normalize_review_clauses_list(json.load(f))
                except Exception as exc:
                    logger.warning(f"[Review] Could not read local review JSON: {exc}")

        if clauses:
            clause_rows = list_clauses_for_document(document_id, current_user["tenant_id"])
            status_map = {}
            for row in clause_rows:
                # row: (clause_id, clause, content_id, content, page_number,
                #       edited_clause, comment, approval_status)
                status_map[row[2]] = {
                    "status": row[7],
                    "edited_content": row[5],
                    "comment": row[6],
                }

            sugs = list_suggestions_for_document(
                document_id, include_all=True, tenant_id=current_user["tenant_id"]
            )
            sug_map: dict = {}
            for srow in sugs:
                cid_sug = srow[1]
                sug_map.setdefault(cid_sug, []).append({
                    "id": srow[0],
                    "change_type": srow[2],
                    "original_text": srow[3],
                    "suggested_text": srow[4],
                    "author": srow[5],
                    "timestamp": srow[6].isoformat() if srow[6] else None,
                    "status": srow[7],
                    "reject_reason": srow[8] if len(srow) > 8 else None,
                })

            cmt_rows = list_clause_comments_for_document(
                document_id, current_user["tenant_id"]
            )
            cmt_map: dict = {}
            for crow in cmt_rows:
                cmt_map.setdefault(crow[1], []).append({
                    "id": crow[0],
                    "author": crow[2],
                    "author_id": crow[3],
                    "text": crow[4],
                    "timestamp": crow[5].isoformat() if crow[5] else None,
                })

            for clause in clauses:
                cid = clause.get("content_id")
                if not cid:
                    continue
                db_vals = status_map.get(cid, {})
                clause["status"] = db_vals.get("status") or "pending"
                clause["comment"] = db_vals.get("comment", "")
                orig_content = clause.get("content", "")
                accepted_content = db_vals.get("edited_content") or orig_content
                clause["edited_content"] = accepted_content

                clause_sugs = sug_map.get(cid, [])
                clause["suggestions"] = clause_sugs
                clause["comments"] = cmt_map.get(cid, [])

                preview_content = accepted_content
                for sug in clause_sugs:
                    if sug["status"] == "pending":
                        if sug["original_text"] == preview_content:
                            preview_content = sug["suggested_text"]
                        elif sug["original_text"] in preview_content:
                            preview_content = preview_content.replace(
                                sug["original_text"], sug["suggested_text"], 1
                            )
                clause["preview_content"] = preview_content
                clause["html_diff"] = (
                    _granular_diff(orig_content, preview_content)
                    if preview_content != orig_content
                    else orig_content
                )

            return Response({"document": doc, "clauses": clauses, "status": "complete"})

        # Fallback: show clauses directly when no review_data is available.
        clauses_fallback = _clauses_fallback_from_db(document_id, current_user["tenant_id"])
        if clauses_fallback:
            return Response({"document": doc, "clauses": clauses_fallback, "status": "complete"})

        # No clauses yet: distinguish a failed extraction from one still running
        # so the UI can show an error instead of polling 'processing' forever.
        if str(doc.get("status", "")).lower() == "failed":
            return Response({"document": doc, "clauses": [], "status": "failed"})
        return Response({"document": doc, "clauses": [], "status": "processing"})


def _normalize_review_content_id(val) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _normalize_review_clauses_list(raw) -> list:
    """Coerce review_data from DB / JSON file into a list of clause dicts."""
    if raw is None:
        return []
    if isinstance(raw, list):
        return [c for c in raw if isinstance(c, dict)]
    if isinstance(raw, dict):
        for key in ("clauses", "items", "data", "review"):
            inner = raw.get(key)
            if isinstance(inner, list):
                return [c for c in inner if isinstance(c, dict)]
        if any(k in raw for k in ("content_id", "content", "clause_type")):
            return [raw]
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return _normalize_review_clauses_list(parsed)
    return []


def _matched_standard_text(clause: dict) -> str:
    """matched_clause may be a dict (legacy), a bare string, or None."""
    mc = clause.get("matched_clause")
    if isinstance(mc, dict):
        txt = mc.get("content", "") or ""
        return txt if isinstance(txt, str) else str(txt)
    if isinstance(mc, str):
        return mc
    return ""


def _clause_text_for_llm(clause: dict) -> str:
    txt = clause.get("content")
    if txt is None:
        txt = clause.get("clause") or ""
    return txt if isinstance(txt, str) else str(txt)


# ── /documents/review/{id}/ask-llm ────────────────────────────────────────────

class AskLLMView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        tenant_id = get_tenant_id(request)
        data = request.data or {}
        content_id = data.get("content_id")
        question = data.get("question")
        if not content_id or not question:
            return Response(
                {"error": "content_id and question required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        clauses_raw = None
        try:
            clauses_raw = get_review_data(document_id)
        except Exception as exc:
            logger.error(f"[AskLLM] get_review_data failed for {document_id}: {exc}")
            return Response(
                {"error": "Could not load stored review data for this document."},
                status=status.HTTP_502_BAD_GATEWAY,
            )

        clauses = _normalize_review_clauses_list(clauses_raw)
        if not clauses:
            review_path = REVIEWS_DIR / f"{document_id}.json"
            if review_path.exists():
                try:
                    with open(review_path, "r", encoding="utf-8") as f:
                        clauses = _normalize_review_clauses_list(json.load(f))
                except Exception as exc:
                    logger.warning(f"[AskLLM] Could not read local review JSON: {exc}")
        if not clauses:
            clauses = _clauses_fallback_from_db(document_id, tenant_id)
        if not clauses:
            return Response(
                {
                    "error": (
                        "No clause data for this document yet. "
                        "Wait for extraction/review to finish, or ensure rows exist in "
                        "`laccis.clauses` / `laccis.document_reviews` for this document id."
                    ),
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        cid_q = _normalize_review_content_id(content_id)
        clause = next(
            (
                c
                for c in clauses
                if _normalize_review_content_id(c.get("content_id")) == cid_q
            ),
            None,
        )
        if not clause:
            return Response(
                {"error": "Clause not found in review payload"},
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            from apps.laccis.ai.llm.reasoning import compare_clauses

            client_text = _clause_text_for_llm(clause)
            standard_text = _matched_standard_text(clause)
            clause_type = clause.get("clause_type") or "Unknown"
            risk = clause.get("risk") or "Unknown"
            if not isinstance(clause_type, str):
                clause_type = str(clause_type)
            if not isinstance(risk, str):
                risk = str(risk)

            answer = compare_clauses(
                client_text,
                standard_text,
                clause_type,
                risk,
                user_question=str(question).strip(),
            )
            return Response({"answer": answer, "content_id": content_id})
        except Exception as exc:
            logger.error(f"ask-llm error: {exc}")
            return Response({"error": f"LLM error: {exc}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
