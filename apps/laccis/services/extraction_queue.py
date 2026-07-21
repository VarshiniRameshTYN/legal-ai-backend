from __future__ import annotations

import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from django.db import connection
from django.db import transaction

from apps.laccis.services.document_service import set_status, trigger_extraction
from apps.laccis.utils.logger import logger


_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="laccis-extract")
_INFLIGHT: set[str] = set()
_LOCK = threading.Lock()
_RECOVERY_STARTED = False
_RECOVERY_LOCK_ID = 8_041_043


def _submit_extraction(
    file_name: str,
    document_id: str,
    document_type: str,
    source: str,
    tenant_id: str,
    original_contract_id: str = "",
) -> bool:
    with _LOCK:
        if document_id in _INFLIGHT:
            return False
        _INFLIGHT.add(document_id)

    def _run() -> None:
        try:
            trigger_extraction(
                file_name,
                document_id,
                document_type,
                source,
                tenant_id,
                original_contract_id=original_contract_id,
            )
        finally:
            with _LOCK:
                _INFLIGHT.discard(document_id)

    _EXECUTOR.submit(_run)
    return True


def schedule_extraction(
    file_name: str,
    document_id: str,
    document_type: str,
    source: str,
    tenant_id: str,
    *,
    original_contract_id: str = "",
) -> None:
    """
    Queue extraction after the surrounding DB transaction commits.

    This keeps upload requests fast while avoiding per-request unbounded thread
    creation. The document status is marked as processing before the task is
    handed to the shared executor so the UI can poll deterministically.
    """
    try:
        set_status(document_id, "processing")
    except Exception as exc:
        logger.warning(f"[ExtractionQueue] Could not mark {document_id} processing: {exc}")

    def _enqueue() -> None:
        submitted = _submit_extraction(
            file_name,
            document_id,
            document_type,
            source,
            tenant_id,
            original_contract_id=original_contract_id,
        )
        if submitted:
            logger.info(f"[ExtractionQueue] queued {document_id}")
        else:
            logger.info(f"[ExtractionQueue] skipped duplicate queue for {document_id}")

    transaction.on_commit(_enqueue)


def start_recovery_worker() -> None:
    """
    Re-queue any rows left in processing status after a worker restart.
    """
    global _RECOVERY_STARTED
    with _LOCK:
        if _RECOVERY_STARTED:
            return
        _RECOVERY_STARTED = True

    skip_commands = {"makemigrations", "migrate", "collectstatic", "check", "test", "shell", "dbshell"}
    if any(arg in skip_commands for arg in sys.argv[1:]):
        return

    def _recover() -> None:
        lock_acquired = False
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT pg_try_advisory_lock(%s)", (_RECOVERY_LOCK_ID,))
                lock_acquired = bool(cur.fetchone()[0])
                if not lock_acquired:
                    logger.info("[ExtractionQueue] recovery lock already held; skipping duplicate startup scan")
                    return

                cur.execute(
                    """
                    SELECT id, COALESCE(s3_key, ''), COALESCE(document_type, ''), COALESCE(tenant_id, '')
                    FROM laccis.documents
                    WHERE status = 'processing'
                    """
                )
                rows = cur.fetchall()
        except Exception as exc:
            logger.warning(f"[ExtractionQueue] recovery scan failed: {exc}")
            return
        finally:
            if lock_acquired:
                try:
                    with connection.cursor() as cur:
                        cur.execute("SELECT pg_advisory_unlock(%s)", (_RECOVERY_LOCK_ID,))
                except Exception as exc:
                    logger.warning(f"[ExtractionQueue] recovery unlock failed: {exc}")

        for document_id, s3_key, document_type, tenant_id in rows:
            if not s3_key:
                continue
            source = "legal" if document_type == "template" else "client"
            _submit_extraction(s3_key, document_id, document_type, source, tenant_id)

        if rows:
            logger.info(f"[ExtractionQueue] recovery queued {len(rows)} processing document(s)")

    threading.Thread(target=_recover, name="laccis-recovery", daemon=True).start()
