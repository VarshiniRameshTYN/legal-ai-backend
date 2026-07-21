"""
laccis/services/identity_service.py — map NiFo users onto laccis.users rows.

LACCIS's original bcrypt / JWT signup+login flow is gone. Every authenticated
NiFo request carries an `email` on `request.user`; we look up the matching row
in `laccis.users`. If no row exists we auto-create one with role `legal_team`
so the caller has a stable identity for activity logging.

Admins can switch their effective role via the `X-View-As` request header
(values: admin | legal_team | client). Only users whose laccis role is
`admin` are allowed to switch context.

tenant_id is derived from the NiFo user's org FK:
  enterprise-<id>  for Enterprise org members
  startup-<id>     for Startup org members
  tyn              for TYN internal users with neither org
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Dict, Optional

from apps.laccis.utils.database import laccis_cursor
from apps.laccis.utils.logger import logger


DEFAULT_NEW_USER_ROLE = "legal_team"
SWITCHABLE_ROLES = frozenset({"admin", "legal_team", "client"})


# ── Tenant helpers ────────────────────────────────────────────────────────────

DEMO_TENANT_ID = "tyn"


def get_tenant_id(request) -> str:
    """Derive a stable tenant string from the NiFo user's org FK.

    Internal @theyellow.network accounts always share the single demo tenant
    ("tyn"), regardless of their individual enterprise_id/startup_id — the demo
    is run by many different Yellow Network logins, and they must all see the
    same prepared contracts/templates rather than being split across whichever
    org FK each account happens to carry.
    """
    user = request.user
    email = (getattr(user, "email", "") or "").lower()
    if email.endswith("@theyellow.network"):
        return DEMO_TENANT_ID

    enterprise_id = getattr(user, 'enterprise_id', None)
    if enterprise_id:
        return f"enterprise-{enterprise_id}"
    startup_id = getattr(user, 'startup_id', None)
    if startup_id:
        return f"startup-{startup_id}"
    return DEMO_TENANT_ID


# ── Role helpers ──────────────────────────────────────────────────────────────

def get_effective_role(request, actual_role: str) -> str:
    """
    Return the role the caller wants to act as (via the X-View-As header).

    Real admins may switch; internal demo accounts (@theyellow.network) may too,
    so any yellow-network user can drive the demo personas — matching the
    invoice-analyzer demo-role gate. Everyone else gets their actual role.
    """
    email = (getattr(getattr(request, "user", None), "email", "") or "").lower()
    is_demo_user = email.endswith("@theyellow.network")
    if actual_role != "admin" and not is_demo_user:
        return actual_role
    view_as = request.headers.get("X-View-As", "").strip().lower()
    return view_as if view_as in SWITCHABLE_ROLES else actual_role


# ── DB helpers ────────────────────────────────────────────────────────────────

def get_user_by_email(email: str) -> Optional[Dict]:
    """Fetch the laccis.users row keyed by email, or None."""
    with laccis_cursor() as cur:
        cur.execute(
            """
            SELECT id, name, email, role, nda_accepted, nda_accepted_at,
                   nda_rejected, created_at, tenant_id
            FROM laccis.users
            WHERE email = %s
            """,
            (email,),
        )
        row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "user_id": row[0],
        "name": row[1],
        "email": row[2],
        "role": row[3],
        "nda_accepted": row[4],
        "nda_accepted_at": row[5].isoformat() if row[5] else None,
        "nda_rejected": row[6],
        "created_at": row[7].isoformat() if row[7] else None,
        "tenant_id": row[8] or "",
    }


def ensure_laccis_user(email: str, name: str = "", tenant_id: str = "") -> Dict:
    """
    Return the laccis.users row for `email`, inserting a default row if it
    doesn't exist yet. New users get role=`legal_team`. password_hash is
    stored as an empty string because NiFo authenticates upstream.

    If the row exists but has an empty tenant_id, back-fills it with the
    supplied value so pre-migration rows are fixed on first login.
    """
    existing = get_user_by_email(email)
    if existing:
        if tenant_id and not existing.get("tenant_id"):
            with laccis_cursor() as cur:
                cur.execute(
                    "UPDATE laccis.users SET tenant_id = %s WHERE email = %s",
                    (tenant_id, email),
                )
            existing["tenant_id"] = tenant_id
        return existing

    user_id = f"legal-{uuid.uuid4().hex[:8]}"
    created_at = datetime.now()
    safe_name = name or email.split("@")[0]

    with laccis_cursor() as cur:
        cur.execute(
            """
            INSERT INTO laccis.users
                (id, name, email, password_hash, role, nda_accepted, created_at, tenant_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (user_id, safe_name, email, "", DEFAULT_NEW_USER_ROLE, False, created_at, tenant_id),
        )
    logger.info(f"[IDENTITY] Auto-provisioned LACCIS user for {email} as {DEFAULT_NEW_USER_ROLE}")
    return get_user_by_email(email) or {
        "id": user_id,
        "user_id": user_id,
        "name": safe_name,
        "email": email,
        "role": DEFAULT_NEW_USER_ROLE,
        "nda_accepted": False,
        "nda_rejected": False,
        "created_at": created_at.isoformat(),
        "tenant_id": tenant_id,
    }


def resolve_request_user(request) -> Dict:
    """
    Resolve the current request's NiFo user onto a laccis.users row.
    Applies X-View-As role switching for admin users.
    Called by every view that needs LACCIS role/identity.

    The returned dict always includes `tenant_id` — callers must pass it
    through to every service function that inserts or lists data.
    """
    email = getattr(request.user, "email", None) or ""
    if not email:
        return {
            "id": "",
            "user_id": "",
            "name": "",
            "email": "",
            "role": "",
            "nda_accepted": False,
            "nda_rejected": False,
            "tenant_id": "",
        }

    tenant_id = get_tenant_id(request)

    name_getter = getattr(request.user, "get_full_name", None)
    name = name_getter() if callable(name_getter) else ""
    if not name:
        name = getattr(request.user, "username", "") or email.split("@")[0]

    user = ensure_laccis_user(email, name=name, tenant_id=tenant_id)
    user["role"] = get_effective_role(request, user["role"])
    user["tenant_id"] = tenant_id
    return user
