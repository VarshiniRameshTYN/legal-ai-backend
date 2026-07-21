# Backward-compat shim — import from identity_service instead.
from apps.laccis.services.identity_service import (  # noqa: F401
    get_user_by_email,
    ensure_laccis_user,
    resolve_request_user,
    get_effective_role,
)
