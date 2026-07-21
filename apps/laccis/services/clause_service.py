"""
laccis/services/clause_service.py — raw-SQL CRUD against:
  laccis.clauses
  laccis.edited_clauses
  laccis.clause_suggestions
  laccis.document_reviews
"""

from __future__ import annotations

import json
import logging
import uuid
from typing import Optional

from apps.laccis.utils.database import laccis_cursor

logger = logging.getLogger(__name__)


# ── Basic clause reads ────────────────────────────────────────────────────────

def get_clause(content_id: str):
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT content FROM laccis.clauses WHERE content_id = %s",
            (content_id,),
        )
        row = cur.fetchone()
    return row[0] if row else None


def get_clause_with_document(content_id: str, document_id: str):
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT clause_id, clause, content_id, content, page_number, document, document_id
            FROM laccis.clauses
            WHERE content_id = %s AND document_id = %s
            """,
            (content_id, document_id),
        )
        return cur.fetchone()


def list_clauses_for_document(document_id: str, tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT c.clause_id, c.clause, c.content_id, c.content, c.page_number,
                   e.edited_clause, e.comment, c.approval_status
            FROM laccis.clauses c
            LEFT JOIN laccis.edited_clauses e ON c.content_id = e.content_id
            WHERE c.document_id = %s AND c.tenant_id = %s
            ORDER BY c.page_number ASC, c.ctid ASC
            """,
            (document_id, tenant_id),
        )
        return cur.fetchall()


def list_template_clauses(template_id: str, tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT clause_id, clause, content_id, content, page_number
            FROM laccis.clauses
            WHERE document_id = %s AND tenant_id = %s
            ORDER BY page_number ASC
            """,
            (template_id, tenant_id),
        )
        return cur.fetchall()


def set_clause_approval(content_id: str, new_status: str) -> bool:
    with laccis_cursor() as cur:
        cur.execute(
            "UPDATE laccis.clauses SET approval_status = %s WHERE content_id = %s RETURNING id",
            (new_status, content_id),
        )
        return cur.fetchone() is not None


# ── edited_clauses upsert (edits + comments) ─────────────────────────────────

def upsert_edit(content_id: str, original_content: str, edited_content: str) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.edited_clauses (content_id, original_clause, edited_clause, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (content_id) DO UPDATE
            SET edited_clause = EXCLUDED.edited_clause, updated_at = NOW()
            """,
            (content_id, original_content, edited_content),
        )


def upsert_comment(content_id: str, original_content: str, comment: str) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.edited_clauses (content_id, original_clause, comment, updated_at)
            VALUES (%s, %s, %s, NOW())
            ON CONFLICT (content_id) DO UPDATE
            SET comment = EXCLUDED.comment, updated_at = NOW()
            """,
            (content_id, original_content, comment),
        )


def get_edited_text(content_id: str) -> Optional[str]:
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT edited_clause FROM laccis.edited_clauses WHERE content_id = %s",
            (content_id,),
        )
        row = cur.fetchone()
    return row[0] if row else None


def apply_suggestion_to_edits(content_id: str, updated_content: str) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.edited_clauses (content_id, original_clause, edited_clause, updated_at)
            SELECT content_id, content, %s, NOW()
            FROM laccis.clauses
            WHERE content_id = %s
            ON CONFLICT (content_id) DO UPDATE
            SET edited_clause = EXCLUDED.edited_clause, updated_at = NOW()
            """,
            (updated_content, content_id),
        )


# ── clause_suggestions ───────────────────────────────────────────────────────

def create_suggestion(
    *,
    document_id: str,
    content_id: str,
    original_text: str,
    suggested_text: str,
    author: str = "TYN Legal Team",
    tenant_id: str = "",
) -> dict:
    """Insert a new row and return the suggestion metadata."""
    if not original_text and suggested_text:
        change_type = "insert"
    elif original_text and not suggested_text:
        change_type = "delete"
    else:
        change_type = "replace"

    clause_row = get_clause_with_document(content_id, document_id)
    if not clause_row:
        return None

    clause_id_val, clause_val, content_id_val, content_val, page_num, doc_label, _ = clause_row

    sug_id = f"sug-{uuid.uuid4().hex[:8]}"
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.clause_suggestions
                (id, document_id, clause_id, clause, content_id, content, page_number,
                 document, change_type, original_text, suggested_text, author,
                 timestamp, status, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW(), 'pending', %s)
            """,
            (
                sug_id, document_id, clause_id_val, clause_val, content_id_val,
                content_val, page_num, doc_label, change_type,
                original_text, suggested_text, author, tenant_id,
            ),
        )
    return {"suggestion_id": sug_id, "change_type": change_type}


def get_suggestion(sug_id: str, document_id: str):
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, content_id, original_text, suggested_text, status
            FROM laccis.clause_suggestions
            WHERE id = %s AND document_id = %s
            """,
            (sug_id, document_id),
        )
        return cur.fetchone()


def set_suggestion_status(sug_id: str, new_status: str, reason: Optional[str] = None) -> None:
    """Update suggestion status. When rejecting, optionally persist a reason."""
    if new_status == "rejected" and reason is not None:
        with laccis_cursor() as cur:
            cur.execute(
                "UPDATE laccis.clause_suggestions SET status = %s, reject_reason = %s WHERE id = %s",
                (new_status, reason, sug_id),
            )
    else:
        with laccis_cursor() as cur:
            cur.execute(
                "UPDATE laccis.clause_suggestions SET status = %s WHERE id = %s",
                (new_status, sug_id),
            )


def list_suggestions_for_document(
    document_id: str,
    include_all: bool = False,
    tenant_id: str = "",
) -> list:
    status_filter = "" if include_all else "AND status IN ('pending', 'accepted')"
    sql = f"""
        SELECT id, content_id, change_type, original_text, suggested_text,
               author, timestamp, status, reject_reason
        FROM laccis.clause_suggestions
        WHERE document_id = %s AND tenant_id = %s {status_filter}
        ORDER BY timestamp ASC
    """
    with laccis_cursor() as cur:
        cur.execute(sql, (document_id, tenant_id))
        return cur.fetchall()


def list_active_suggestions_raw(document_id: str, tenant_id: str = ""):
    """Variant returning the columns used by the docx-generation code paths."""
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT content_id, original_text, suggested_text, author, timestamp, status
            FROM laccis.clause_suggestions
            WHERE document_id = %s AND tenant_id = %s AND status IN ('pending', 'accepted')
            ORDER BY timestamp ASC
            """,
            (document_id, tenant_id),
        )
        return cur.fetchall()


# ── document_reviews ─────────────────────────────────────────────────────────

def get_review_data(document_id: str):
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT review_data FROM laccis.document_reviews WHERE document_id = %s",
            (document_id,),
        )
        row = cur.fetchone()
    if row is None:
        return None
    data = row[0]
    try:
        if isinstance(data, str):
            return json.loads(data)
        return data
    except json.JSONDecodeError as exc:
        logger.error("get_review_data: invalid JSON for document_id=%s: %s", document_id, exc)
        return None


def list_review_data_with_document_type(tenant_id: str = "") -> list:
    """All (document_type, review_data) pairs for a tenant — used to build the
    dashboard risk heat map without re-deriving risk per clause."""
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT d.document_type, r.review_data
            FROM laccis.document_reviews r
            JOIN laccis.documents d ON d.id = r.document_id
            WHERE r.tenant_id = %s
            """,
            (tenant_id,),
        )
        return cur.fetchall()


def upsert_review_data(document_id: str, review_data: list) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.document_reviews (document_id, review_data)
            VALUES (%s, %s)
            ON CONFLICT (document_id) DO UPDATE
            SET review_data = EXCLUDED.review_data, created_at = NOW()
            """,
            (document_id, json.dumps(review_data)),
        )


# ── clause_comments (threaded conversation per clause) ───────────────────────

def create_clause_comment(
    *,
    document_id: str,
    content_id: str,
    author: str,
    author_id: str,
    text: str,
    tenant_id: str = "",
) -> dict:
    """Append a comment to a clause's thread. Returns the new row."""
    comment_id = f"cmt-{uuid.uuid4().hex[:10]}"
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.clause_comments
                (id, document_id, content_id, author, author_id, text, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, document_id, content_id, author, author_id, text,
                      created_at, tenant_id
            """,
            (comment_id, document_id, content_id, author, author_id, text, tenant_id),
        )
        row = cur.fetchone()
    return {
        "id": row[0],
        "document_id": row[1],
        "content_id": row[2],
        "author": row[3],
        "author_id": row[4],
        "text": row[5],
        "timestamp": row[6].isoformat() if row[6] else None,
    }


def list_clause_comments_for_document(document_id: str, tenant_id: str = "") -> list:
    """All comments for one doc, ordered oldest first."""
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, content_id, author, author_id, text, created_at
            FROM laccis.clause_comments
            WHERE document_id = %s AND tenant_id = %s
            ORDER BY created_at ASC
            """,
            (document_id, tenant_id),
        )
        return cur.fetchall()


def delete_clause_comment(comment_id: str, author_id: str) -> bool:
    """Hard-delete a comment. Only the author may delete their own comment."""
    with laccis_cursor() as cur:
        cur.execute(
            "DELETE FROM laccis.clause_comments WHERE id = %s AND author_id = %s RETURNING id",
            (comment_id, author_id),
        )
        return cur.fetchone() is not None
