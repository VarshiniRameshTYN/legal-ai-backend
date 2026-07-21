"""
laccis/services/activity_service.py — append to laccis.activity_log.

Port of the FastAPI `record_activity()` helper.
"""

import uuid
from datetime import datetime

from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.logger import logger


def record_activity(
    user_id: str,
    client_id: str,
    action: str,
    details: str = "",
    tenant_id: str = "",
) -> None:
    """Append a single row to laccis.activity_log. Never raises."""
    try:
        with laccis_cursor() as cur:
            cur.execute(
                """
                INSERT INTO laccis.activity_log
                    (id, user_id, client_id, action, details, timestamp, tenant_id)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    f"act-{uuid.uuid4().hex[:8]}",
                    user_id,
                    client_id,
                    action,
                    details,
                    datetime.now(),
                    tenant_id,
                ),
            )
    except Exception as e:
        logger.error(f"record_activity error: {e}")


def list_activities(
    role: str,
    user_id: str,
    client_id: str = None,
    tenant_id: str = "",
) -> list:
    with laccis_cursor() as cur:
        if role == "client":
            cur.execute(
                """
                SELECT id, user_id, client_id, action, details, timestamp
                FROM laccis.activity_log
                WHERE client_id = %s AND tenant_id = %s
                ORDER BY timestamp DESC LIMIT 100
                """,
                (user_id, tenant_id),
            )
        elif client_id:
            cur.execute(
                """
                SELECT id, user_id, client_id, action, details, timestamp
                FROM laccis.activity_log
                WHERE client_id = %s AND tenant_id = %s
                ORDER BY timestamp DESC LIMIT 100
                """,
                (client_id, tenant_id),
            )
        else:
            cur.execute(
                """
                SELECT id, user_id, client_id, action, details, timestamp
                FROM laccis.activity_log
                WHERE tenant_id = %s
                ORDER BY timestamp DESC LIMIT 100
                """,
                (tenant_id,),
            )
        rows = cur.fetchall()
    return [
        {
            "id": r[0],
            "user_id": r[1],
            "client_id": r[2],
            "action": r[3],
            "details": r[4],
            "timestamp": r[5].isoformat() if r[5] else None,
        }
        for r in rows
    ]
