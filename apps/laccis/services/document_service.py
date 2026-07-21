"""
laccis/services/document_service.py — CRUD against laccis.documents.

Also hosts `trigger_extraction()` — the background job ported from the
FastAPI `trigger_extraction()` helper. In the Django port this runs inline
(no BackgroundTasks equivalent); heavy ML imports are deferred so the Django
app can boot without them.
"""

from __future__ import annotations

import json
import os
import traceback
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from django.conf import settings

from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.logger import logger


# Local working directories for temporary file storage during extraction.
# S3 is the authoritative store for uploads; the local copy is a working
# cache used by `trigger_extraction` and `Reprocess` to avoid an S3 round-trip
# while a document is actively being reviewed. It is purged on finalize /
# reject so disk usage tracks live-contract count, not all-time uploads.
_DATA_DIR = Path(getattr(settings, "LACCIS_DATA_DIR", "data/laccis"))
UPLOADS_DIR = _DATA_DIR / "uploads"
REVIEWS_DIR = _DATA_DIR / "reviews"
for _d in (UPLOADS_DIR, REVIEWS_DIR):
    try:
        _d.mkdir(parents=True, exist_ok=True)
    except Exception:
        # In read-only contexts this is fine — fallbacks handle it.
        pass


def purge_local_artifacts(document: dict) -> None:
    """
    Remove the local upload-cache file (and any legacy review JSON) for a
    document. Called when the document reaches a terminal state — finalize,
    reject — so the working cache doesn't accumulate forever.

    Authoritative copies live in S3 (uploads) and Postgres (reviews). This
    only removes the local cache; both can be re-fetched if needed.
    """
    if not document:
        return
    document_id = document.get("id")

    # 1. Local upload file. Prefer the recorded `file_path`, fall back to
    #    rebuilding from `s3_key` since that's how `trigger_extraction` locates it.
    file_path = document.get("file_path")
    candidates = []
    if file_path:
        candidates.append(Path(file_path))
    s3_key = document.get("s3_key")
    if s3_key:
        candidates.append(UPLOADS_DIR / s3_key)

    for path in candidates:
        try:
            if path.exists() and path.is_file():
                path.unlink()
                logger.info(f"[Cleanup] Removed local upload cache: {path}")
        except Exception as exc:
            logger.warning(f"[Cleanup] Could not remove {path}: {exc}")

    # 2. Legacy review JSON (we no longer write these, but old docs may have one).
    if document_id:
        review_path = REVIEWS_DIR / f"{document_id}.json"
        try:
            if review_path.exists():
                review_path.unlink()
                logger.info(f"[Cleanup] Removed legacy review JSON: {review_path}")
        except Exception as exc:
            logger.warning(f"[Cleanup] Could not remove {review_path}: {exc}")


# ── Document CRUD ─────────────────────────────────────────────────────────────

def insert_document(doc: dict) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.documents
                (id, filename, document_type, user_id, user_email, user_role,
                 size, status, shared_with, uploaded_at, file_path, s3_url, s3_key,
                 is_finalized, client_marked_final, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                doc["id"], doc["filename"], doc["document_type"], doc["user_id"],
                doc["user_email"], doc["user_role"], doc["size"], doc["status"],
                json.dumps(doc["shared_with"]), doc["uploaded_at"], doc["file_path"],
                doc["s3_url"], doc["s3_key"], doc["is_finalized"],
                doc["client_marked_final"], doc.get("tenant_id", ""),
            ),
        )


def insert_template_document(*, tmpl_id, filename, template_type, user_id, user_email,
                             user_role, size, s3_key, s3_url, file_path, tenant_id="") -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.documents
                (id, filename, document_type, template_type, user_id, user_email,
                 user_role, size, status, shared_with, uploaded_at, s3_key, s3_url,
                 file_path, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                tmpl_id, filename, "template", template_type, user_id, user_email,
                user_role, size, "uploaded", json.dumps([]), datetime.now(),
                s3_key, s3_url, file_path, tenant_id,
            ),
        )


def get_document(document_id: str, tenant_id: str = "") -> Optional[dict]:
    where_clause = "id = %s"
    params = [document_id]
    if tenant_id:
        where_clause += " AND tenant_id = %s"
        params.append(tenant_id)

    with laccis_cursor() as cur:
        cur.execute(
            f"""
            SELECT id, filename, document_type, user_id, user_email, user_role,
                   size, status, shared_with, uploaded_at, file_path, s3_url, s3_key,
                   google_doc_id, template_type, is_finalized, client_marked_final,
                   tenant_id
            FROM laccis.documents
            WHERE {where_clause}
            """,
            params,
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0], "filename": row[1], "document_type": row[2],
        "user_id": row[3], "user_email": row[4], "user_role": row[5],
        "size": row[6], "status": row[7], "shared_with": row[8],
        "uploaded_at": row[9].isoformat() if row[9] else None,
        "file_path": row[10], "s3_url": row[11], "s3_key": row[12],
        "google_doc_id": row[13], "template_type": row[14],
        "is_finalized": row[15], "client_marked_final": row[16],
        "tenant_id": row[17] or "",
    }


def list_documents_for(role: str, user_id: str, tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        if role in ("admin", "legal_team"):
            cur.execute(
                """
                SELECT id, user_id, filename, document_type, status, uploaded_at,
                       s3_key, size, shared_with, is_finalized, client_marked_final,
                       user_role
                FROM laccis.documents
                WHERE tenant_id = %s
                ORDER BY uploaded_at DESC
                """,
                (tenant_id,),
            )
        else:
            # Exclude templates explicitly — View-As doesn't create a separate
            # identity, it's the same user_id under a different effective
            # role, so an admin's own legal-side template uploads otherwise
            # match `user_id = %s` and leak into the client's personal
            # document list.
            cur.execute(
                """
                SELECT id, user_id, filename, document_type, status, uploaded_at,
                       s3_key, size, shared_with, is_finalized, client_marked_final,
                       user_role
                FROM laccis.documents
                WHERE tenant_id = %s
                  AND document_type != 'template'
                  AND (user_id = %s OR shared_with @> %s::jsonb)
                ORDER BY uploaded_at DESC
                """,
                (tenant_id, user_id, json.dumps([user_id])),
            )
        rows = cur.fetchall()
    return [
        {
            "id": r[0], "user_id": r[1], "filename": r[2], "document_type": r[3],
            "status": r[4], "uploaded_at": r[5].isoformat() if r[5] else None,
            "s3_key": r[6], "size": r[7], "shared_with": r[8],
            "is_finalized": r[9], "client_marked_final": r[10], "user_role": r[11],
        }
        for r in rows
    ]


def list_templates(tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, filename, template_type, uploaded_at
            FROM laccis.documents
            WHERE document_type = 'template' AND tenant_id = %s
            """,
            (tenant_id,),
        )
        rows = cur.fetchall()
    return [
        {
            "id": r[0],
            "filename": r[1],
            "template_type": r[2],
            "uploaded_at": r[3].isoformat() if r[3] else None,
        }
        for r in rows
    ]


def count_and_total_size(tenant_id: str = "") -> dict:
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT COUNT(*), COALESCE(SUM(size), 0) FROM laccis.documents WHERE tenant_id = %s",
            (tenant_id,),
        )
        row = cur.fetchone()
    return {"total_documents": row[0], "total_size": row[1]}


def set_status(document_id: str, status: str, by_user: str = None) -> None:
    with laccis_cursor() as cur:
        if status == "approved":
            cur.execute(
                "UPDATE laccis.documents SET status = 'approved', approved_at = %s, approved_by = %s WHERE id = %s",
                (datetime.now(), by_user, document_id),
            )
        elif status == "rejected":
            cur.execute(
                "UPDATE laccis.documents SET status = 'rejected', rejected_at = %s, rejected_by = %s WHERE id = %s",
                (datetime.now(), by_user, document_id),
            )
        else:
            cur.execute(
                "UPDATE laccis.documents SET status = %s WHERE id = %s",
                (status, document_id),
            )


def set_google_doc_id(document_id: str, doc_id: Optional[str]) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            "UPDATE laccis.documents SET google_doc_id = %s WHERE id = %s",
            (doc_id, document_id),
        )


def toggle_finalize(document_id: str) -> dict:
    """Toggle is_finalized, enforcing the single-final rule per client × doc_type."""
    with laccis_cursor() as cur:
        if document_id.startswith("sc-"):
            cur.execute(
                "SELECT document_type, client_id, is_finalized, filename FROM laccis.shared_contracts WHERE id = %s",
                (document_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            doc_type, doc_client_id, current_final, filename = row
        else:
            cur.execute(
                "SELECT document_type, user_id, is_finalized, filename FROM laccis.documents WHERE id = %s",
                (document_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            doc_type, doc_client_id, current_final, filename = row

        new_status = not current_final
        if new_status:
            cur.execute(
                "UPDATE laccis.shared_contracts SET is_finalized = false WHERE client_id = %s AND document_type = %s AND id != %s",
                (doc_client_id, doc_type, document_id),
            )
            cur.execute(
                "UPDATE laccis.documents SET is_finalized = false WHERE user_id = %s AND document_type = %s AND id != %s",
                (doc_client_id, doc_type, document_id),
            )

        if document_id.startswith("sc-"):
            cur.execute(
                "UPDATE laccis.shared_contracts SET is_finalized = %s WHERE id = %s",
                (new_status, document_id),
            )
        else:
            cur.execute(
                "UPDATE laccis.documents SET is_finalized = %s WHERE id = %s",
                (new_status, document_id),
            )

    return {
        "doc_client_id": doc_client_id,
        "document_type": doc_type,
        "filename": filename,
        "is_finalized": new_status,
    }


def fetch_admin_ids(tenant_id: str = "") -> list:
    """Return IDs of all admin/legal_team users in this tenant — used to auto-share on client upload."""
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT id FROM laccis.users WHERE role IN ('admin', 'legal_team') AND tenant_id = %s",
            (tenant_id,),
        )
        return [row[0] for row in cur.fetchall()]


def fetch_email_for_user(user_id: str) -> Optional[str]:
    with laccis_cursor() as cur:
        cur.execute("SELECT email FROM laccis.users WHERE id = %s", (user_id,))
        row = cur.fetchone()
    return row[0] if row else None


# ── Background extraction (FastAPI BackgroundTasks equivalent) ────────────────

def _compare_with_original(
    document_id: str,
    original_contract_id: str,
    tenant_id: str = "",
) -> None:
    """
    After clause extraction from a client-uploaded redline, compare each
    extracted clause against the corresponding section in the original shared
    contract.

    Effect on the DB:
      - laccis.clauses.content  → original contract text  (what legal sent)
      - laccis.edited_clauses.edited_clause → client's version  (what they changed)

    This makes DocumentReviewView's html_diff show "original → client edits"
    so the legal team can see exactly what the client changed.
    """
    from apps.laccis.extracter.extract import extract_text_from_file
    from apps.laccis.extracter.clause_engine import classify_clause, parse_text
    from apps.laccis.utils.s3 import get_object_bytes

    # 1. Look up the original shared contract record.
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT s3_key, file_path FROM laccis.shared_contracts WHERE id = %s",
            (original_contract_id,),
        )
        orig_row = cur.fetchone()

    if not orig_row:
        logger.warning(f"[Compare] Original contract {original_contract_id} not found — skipping diff")
        return

    orig_s3_key, _orig_file_path = orig_row
    if not orig_s3_key:
        logger.warning(f"[Compare] Original contract {original_contract_id} has no S3 key — skipping diff")
        return

    # 2. Fetch the original's bytes from S3 and extract its text.
    orig_data = get_object_bytes(orig_s3_key)
    if not orig_data:
        logger.warning(f"[Compare] Original file not accessible in S3 for {original_contract_id}")
        return

    try:
        orig_text = extract_text_from_file(orig_s3_key, orig_data)
    except Exception as exc:
        logger.error(f"[Compare] Failed to extract original text: {exc}")
        return

    # Client clauses may be keyed by a literal heading (agentic extractor) or
    # a closed-taxonomy category (rule-based fallback) depending on which
    # extractor ran for that upload — register the original under both so
    # the lookup below succeeds either way.
    orig_blocks = parse_text(orig_text)
    orig_by_type: dict = {}
    for block in orig_blocks:
        content = block.get("content", "").strip()
        if not content:
            continue
        heading = block.get("heading", "").strip()
        category = classify_clause(content)
        for key in {heading, category}:
            if not key:
                continue
            orig_by_type[key] = orig_by_type.get(key, "") + ("\n\n" if key in orig_by_type else "") + content

    if not orig_by_type:
        logger.info(f"[Compare] No sections parsed from original {original_contract_id}")
        return

    # 4. Fetch client's extracted clauses for this document.
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT content_id, clause, content FROM laccis.clauses WHERE document_id = %s AND tenant_id = %s",
            (document_id, tenant_id),
        )
        client_clauses = cur.fetchall()

    if not client_clauses:
        return

    # 5. Match by clause type, then persist the diff.
    matched: list = []
    for content_id, clause_type, client_content in client_clauses:
        original_text = orig_by_type.get(clause_type)
        if not original_text:
            continue
        matched.append((content_id, original_text, client_content or ""))

    if not matched:
        logger.info(f"[Compare] No matching clause types found for {document_id}")
        return

    with laccis_cursor() as cur:
        for content_id, original_text, client_text in matched:
            cur.execute(
                "UPDATE laccis.clauses SET content = %s WHERE content_id = %s",
                (original_text, content_id),
            )
            cur.execute(
                """
                INSERT INTO laccis.edited_clauses
                    (content_id, original_clause, edited_clause, updated_at)
                VALUES (%s, %s, %s, NOW())
                ON CONFLICT (content_id) DO UPDATE
                SET original_clause = EXCLUDED.original_clause,
                    edited_clause   = EXCLUDED.edited_clause,
                    updated_at      = NOW()
                """,
                (content_id, original_text, client_text),
            )

    # 6. Also patch document_reviews so the primary display path shows originals.
    from apps.laccis.services.clause_service import get_review_data, upsert_review_data
    review_data = get_review_data(document_id)
    if isinstance(review_data, list):
        id_to_orig = {cid: orig for cid, orig, _ in matched}
        updated = False
        for clause in review_data:
            cid = clause.get("content_id")
            if cid in id_to_orig:
                clause["content"] = id_to_orig[cid]
                updated = True
        if updated:
            upsert_review_data(document_id, review_data)

    logger.info(f"[Compare] Diff comparison done — {len(matched)} clauses updated for {document_id}")


# Maps the rule-based extractor's closed-taxonomy labels (clause_engine.py)
# onto the agentic extractor's coarse risk_category vocabulary, so risk
# tagging behaves consistently regardless of which extractor produced a
# clause — only used as a fallback when a clause has no risk_category of its
# own (i.e. it came from clause_engine.py, not agentic_extract.py).
_LEGACY_LABEL_TO_RISK_CATEGORY = {
    "Termination": "termination",
    "Indemnity": "indemnification",
    "Confidentiality": "confidentiality",
    "Payment Terms": "payment",
    "Limitation of Liability": "liability",
    "Intellectual Property Rights": "ip",
}


def _legacy_label_to_risk_category(label: str) -> str:
    return _LEGACY_LABEL_TO_RISK_CATEGORY.get(label, "other")


def trigger_extraction(
    file_name: str,
    document_id: str,
    document_type: str = "Unknown",
    source: str = "unknown",
    tenant_id: str = "",
    original_contract_id: str = "",
) -> None:
    """
    Synchronous port of the FastAPI `trigger_extraction()` background job.

    Ran inline from the view; for long-running imports the caller should
    dispatch this via Celery (not yet wired in tyn-server). Heavy ML imports
    are deferred to keep Django boot cheap.
    """
    try:
        # S3 is the single source of truth — read the document bytes directly,
        # no local-disk cache. Fetching by S3 key also works uniformly for the
        # inline, background, and crash-recovery paths (the request's in-memory
        # bytes are long gone in the latter two).
        from apps.laccis.utils.s3 import get_object_bytes
        from apps.laccis.extracter.extract import extract_text_from_file

        logger.info(f"[Extraction] {file_name} (doc={document_type}, src={source})…")

        data = get_object_bytes(file_name)
        if not data:
            raise ValueError(f"Could not fetch {file_name} from S3 for extraction")

        extracted_text = extract_text_from_file(file_name, data)

        # Auto-detect the contract type when the uploader chose "Auto-detect"
        # (or sent no type). The system identifies the type from the text, then
        # persists it and uses it for extraction + template comparison.
        if source == "client" and (document_type or "").strip().lower() in ("", "auto", "unknown"):
            from apps.laccis.services.classification_service import detect_contract_type

            detected = detect_contract_type(extracted_text)
            document_type = detected["type"]
            logger.info(
                "[Extraction] Auto-detected contract type: %s (%s confidence)",
                document_type, detected["confidence"],
            )
            if document_id:
                with laccis_cursor() as cur:
                    cur.execute(
                        "UPDATE laccis.documents SET document_type = %s WHERE id = %s",
                        (document_type, document_id),
                    )

        results = None
        agentic_enabled = getattr(settings, "LACCIS_AGENTIC_EXTRACTION_ENABLED", True)
        if agentic_enabled:
            try:
                from apps.laccis.extracter.agentic_extract import extract_and_classify

                results = extract_and_classify(extracted_text, document=document_type, source=source)
                logger.info(f"[Extraction] Agentic extractor produced {len(results)} clause(s)")
            except Exception as exc:
                logger.warning(
                    f"[Extraction] Agentic extraction failed ({exc!r}) — falling back to rule-based extractor"
                )
                results = None

        if results is None:
            from apps.laccis.extracter.clause_engine import parse_text, process_document

            extracted_blocks = parse_text(extracted_text)
            results = process_document(extracted_blocks, document=document_type, source=source)

        # The rule-based fallback doesn't know about risk_category/is_header
        # (those are agentic-extractor-only concepts) — derive them from its
        # closed-taxonomy label so downstream code (risk tagging, header
        # skip-matching) works identically regardless of which extractor ran.
        for clause in results:
            if "is_header" not in clause or "risk_category" not in clause:
                legacy_label = clause.get("clause", "")
                clause.setdefault("is_header", legacy_label == "Header")
                clause.setdefault("risk_category", _legacy_label_to_risk_category(legacy_label))

        # Persist clauses — merging for client, granular for legal
        with laccis_cursor() as cur:
            if source == "legal":
                clauses_to_insert = []
                for clause in results:
                    clauses_to_insert.append({
                        "clause_id":  clause.get("clause_id") or f"CLZ-{uuid.uuid4().hex[:8].upper()}",
                        "clause":     clause.get("clause", "Unknown"),
                        "content_id": clause.get("content_id") or f"CNT-{uuid.uuid4().hex[:8].upper()}",
                        "content":    clause.get("content", "").strip(),
                        "page_number": clause.get("page_number", 1),
                    })
            else:
                merged_clauses: dict = {}
                for clause in results:
                    ctype = clause.get("clause", "Unknown")
                    ccontent = clause.get("content", "").strip()
                    cpage = clause.get("page_number", 1)
                    if ctype not in merged_clauses:
                        merged_clauses[ctype] = {
                            "clause_id":  clause.get("clause_id") or f"CLZ-{uuid.uuid4().hex[:8].upper()}",
                            "clause":     ctype,
                            "content_id": clause.get("content_id") or f"CNT-{uuid.uuid4().hex[:8].upper()}",
                            "content":    ccontent,
                            "page_number": cpage,
                            "is_header": bool(clause.get("is_header")),
                            "risk_category": clause.get("risk_category", "other"),
                        }
                    else:
                        merged_clauses[ctype]["content"] += "\n\n" + ccontent
                clauses_to_insert = list(merged_clauses.values())

            results = clauses_to_insert
            for clause in clauses_to_insert:
                cur.execute(
                    """
                    INSERT INTO laccis.clauses
                        (clause_id, clause, content_id, content, page_number,
                         document, source, document_id, tenant_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (content_id) DO NOTHING
                    """,
                    (
                        clause["clause_id"], clause["clause"], clause["content_id"],
                        clause["content"], clause["page_number"], document_type,
                        source, document_id, tenant_id,
                    ),
                )

        logger.info(f"[Extraction] Saved {len(results)} clauses")

        # Vector pipeline — best-effort; failures must not roll back clause inserts.
        try:
            if source == "legal":
                # Standard-template clauses are stored as the reference set (in
                # laccis.clauses, source='legal'); client contracts are compared
                # against them directly by the LLM at review time — no embedding
                # step, no pgvector.
                logger.info(f"[Extraction] Standard template stored (tenant={tenant_id} document={document_type})")

            elif source == "client" and document_id:
                from apps.laccis.services.comparison_service import compare_contract

                # LLM comparison: each client clause is aligned to the firm's
                # standard template and risk-scored with legal understanding in a
                # single call — replacing the pgvector cosine match, which missed
                # semantic reversals and needed the whole embedding subsystem.
                final_reviews = compare_contract(results, tenant_id, document_type, document_id=document_id)

                # Postgres (laccis.document_reviews) is the authoritative store
                # for review_data. We used to also write a JSON file under
                # REVIEWS_DIR — that's now skipped to keep disk usage bounded.
                with laccis_cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO laccis.document_reviews (document_id, review_data, tenant_id)
                        VALUES (%s, %s, %s)
                        ON CONFLICT (document_id) DO UPDATE
                        SET review_data = EXCLUDED.review_data,
                            tenant_id = EXCLUDED.tenant_id,
                            created_at = NOW()
                        """,
                        (document_id, json.dumps(final_reviews), tenant_id),
                    )

                logger.info(f"[Extraction] Review pipeline complete — {len(final_reviews)} clauses")
        except Exception as vector_err:
            logger.error(f"[Extraction] Vector pipeline failed: {vector_err}")
            logger.debug(traceback.format_exc())

        # Diff against the original shared contract when the client is responding
        # to a specific document (so clause review shows what they changed).
        if original_contract_id and source == "client":
            try:
                _compare_with_original(document_id, original_contract_id, tenant_id)
            except Exception as cmp_err:
                logger.error(f"[Extraction] Diff comparison failed: {cmp_err}")

        if document_id:
            try:
                set_status(document_id, "uploaded")
            except Exception as status_err:
                logger.error(f"[Extraction] Status update failed: {status_err}")

        logger.info(f"[Extraction] Complete for {file_name}: {len(results)} clauses")
    except Exception as e:
        logger.error(f"[Extraction] Failed for {file_name}: {e}")
        logger.debug(traceback.format_exc())
        # Mark the document failed so the UI can surface an error instead of
        # polling 'processing' forever, and so the recovery worker (which only
        # re-queues 'processing') does not retry it indefinitely.
        if document_id:
            try:
                set_status(document_id, "failed")
            except Exception as status_err:
                logger.error(f"[Extraction] Could not mark {document_id} failed: {status_err}")


def clear_clauses_and_review(document_id: str) -> None:
    with laccis_cursor() as cur:
        cur.execute("DELETE FROM laccis.clauses WHERE document_id = %s", (document_id,))
        cur.execute("DELETE FROM laccis.document_reviews WHERE document_id = %s", (document_id,))
        cur.execute("UPDATE laccis.documents SET status = 'processing' WHERE id = %s", (document_id,))
