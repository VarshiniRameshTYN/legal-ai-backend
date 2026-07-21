"""laccis/services/messaging_service.py — CRUD against laccis.messages."""

import uuid
from datetime import datetime

from apps.laccis.utils.database import laccis_cursor


def send_message(
    sender_id: str,
    recipient_id: str,
    content: str,
    tenant_id: str = "",
) -> dict:
    msg_id = f"msg-{uuid.uuid4().hex[:8]}"
    ts = datetime.now()
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.messages (id, sender_id, recipient_id, content, timestamp, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (msg_id, sender_id, recipient_id, content, ts, tenant_id),
        )
    return {
        "id": msg_id,
        "sender_id": sender_id,
        "recipient_id": recipient_id,
        "content": content,
        "timestamp": ts.isoformat(),
    }


def list_messages_between(user_id: str, other_user_id: str, tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, sender_id, recipient_id, content, timestamp
            FROM laccis.messages
            WHERE tenant_id = %s
              AND ((sender_id = %s AND recipient_id = %s)
               OR  (sender_id = %s AND recipient_id = %s))
            ORDER BY timestamp ASC
            """,
            (tenant_id, user_id, other_user_id, other_user_id, user_id),
        )
        rows = cur.fetchall()
    return [
        {
            "id": r[0],
            "sender_id": r[1],
            "recipient_id": r[2],
            "content": r[3],
            "timestamp": r[4].isoformat() if r[4] else None,
        }
        for r in rows
    ]
