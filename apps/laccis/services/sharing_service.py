"""laccis/services/sharing_service.py — CRUD against laccis.shared_contracts + NDA mandate."""

from datetime import datetime, timezone


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)

from apps.laccis.utils.database import laccis_cursor


def insert_shared_contract(
    *,
    contract_id: str,
    filename: str,
    shared_by: str,
    shared_by_email: str,
    client_id: str,
    message: str,
    document_type: str,
    is_finalized: bool,
    size: int,
    s3_key: str,
    file_path: str,
    tenant_id: str = "",
) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.shared_contracts
                (id, filename, shared_by, shared_by_email, client_id, message,
                 status, shared_at, s3_key, file_path, document_type, is_finalized,
                 size, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                contract_id, filename, shared_by, shared_by_email, client_id, message,
                "pending_review", _utcnow(), s3_key, file_path, document_type,
                is_finalized, size, tenant_id,
            ),
        )


def insert_redline_shared_contract(
    *,
    contract_id: str,
    filename: str,
    shared_by: str,
    shared_by_email: str,
    client_id: str,
    message: str,
    size: int,
    s3_key: str,
    s3_url: str,
    file_path: str,
    tenant_id: str = "",
) -> None:
    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.shared_contracts
                (id, filename, shared_by, shared_by_email, client_id, message,
                 status, shared_at, s3_key, s3_url, file_path, document_type,
                 size, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                contract_id, filename, shared_by, shared_by_email, client_id, message,
                "pending_review", _utcnow(), s3_key, s3_url, file_path, "Redlined",
                size, tenant_id,
            ),
        )


def list_contracts_for_client(client_id: str, tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, filename, document_type, shared_by, shared_by_email, message,
                   size, status, shared_at, s3_key, is_finalized
            FROM laccis.shared_contracts
            WHERE client_id = %s AND tenant_id = %s
            ORDER BY shared_at DESC
            """,
            (client_id, tenant_id),
        )
        rows = cur.fetchall()
    return [
        {
            "id": r[0],
            "filename": r[1],
            "document_type": r[2],
            "shared_by": r[3],
            "shared_by_email": r[4],
            "message": r[5],
            "size": r[6] or 0,
            "status": r[7],
            "shared_at": r[8].astimezone(timezone.utc).isoformat() if r[8] else None,
            "s3_key": r[9],
            "is_finalized": r[10],
        }
        for r in rows
    ]


def list_all_shared(tenant_id: str = "") -> list:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT sc.id, sc.client_id, sc.filename, sc.document_type, sc.status,
                   sc.shared_at, sc.s3_key, sc.size, sc.is_finalized,
                   COALESCE(u.name, sc.client_id) AS client_name
            FROM laccis.shared_contracts sc
            LEFT JOIN laccis.users u ON u.id = sc.client_id
            WHERE sc.tenant_id = %s
            ORDER BY sc.shared_at DESC
            """,
            (tenant_id,),
        )
        rows = cur.fetchall()
    return [
        {
            "id": r[0],
            "client_id": r[1],
            "filename": r[2],
            "document_type": r[3],
            "status": r[4],
            "shared_at": r[5].astimezone(timezone.utc).isoformat() if r[5] else None,
            "s3_key": r[6],
            "size": r[7],
            "is_finalized": r[8],
            "client_name": r[9],
        }
        for r in rows
    ]


def get_user_nda_status(client_id: str):
    with laccis_cursor() as cur:
        cur.execute(
            "SELECT nda_accepted, nda_rejected FROM laccis.users WHERE id = %s",
            (client_id,),
        )
        return cur.fetchone()


def get_latest_nda_template(tenant_id: str = "") -> dict:
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, filename, uploaded_at, size, s3_key, s3_url
            FROM laccis.documents
            WHERE document_type = 'template' AND template_type = 'NDA'
              AND tenant_id = %s
            ORDER BY uploaded_at DESC
            LIMIT 1
            """,
            (tenant_id,),
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "filename": row[1],
        "uploaded_at": row[2].isoformat() if row[2] else None,
        "size": row[3],
        "s3_key": row[4],
        "s3_url": row[5],
    }


def update_shared_contract_status(contract_id: str, client_id: str, new_status: str, *, admin: bool = False) -> str:
    # Admin confirming a deal: verify client has already accepted first
    if new_status == "accepted" and admin:
        with laccis_cursor() as cur:
            cur.execute(
                "SELECT status FROM laccis.shared_contracts WHERE id = %s",
                (contract_id,),
            )
            row = cur.fetchone()
        if not row or row[0] != "accepted":
            return None
        with laccis_cursor() as cur:
            cur.execute(
                "UPDATE laccis.shared_contracts SET status = 'admin_confirmed', accepted_at = %s WHERE id = %s RETURNING filename",
                (_utcnow(), contract_id),
            )
            row = cur.fetchone()
        return row[0] if row else None

    with laccis_cursor() as cur:
        if new_status == "accepted":
            cur.execute(
                "UPDATE laccis.shared_contracts SET status = 'accepted', accepted_at = %s WHERE id = %s AND client_id = %s RETURNING filename",
                (_utcnow(), contract_id, client_id),
            )
        elif admin:
            cur.execute(
                "UPDATE laccis.shared_contracts SET status = %s WHERE id = %s RETURNING filename",
                (new_status, contract_id),
            )
        else:
            cur.execute(
                "UPDATE laccis.shared_contracts SET status = %s WHERE id = %s AND client_id = %s RETURNING filename",
                (new_status, contract_id, client_id),
            )
        row = cur.fetchone()
    return row[0] if row else None


def set_nda_acceptance(user_id: str, accepted: bool) -> None:
    with laccis_cursor() as cur:
        if accepted:
            cur.execute(
                "UPDATE laccis.users SET nda_accepted = TRUE, nda_rejected = FALSE WHERE id = %s",
                (user_id,),
            )
        else:
            cur.execute(
                "UPDATE laccis.users SET nda_accepted = FALSE, nda_rejected = TRUE WHERE id = %s",
                (user_id,),
            )
