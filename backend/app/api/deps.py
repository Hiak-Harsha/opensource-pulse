"""API dependencies for authentication, tenancy, and object-level authorization (BOLA protection)."""

import hmac
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, status

from app.core.config import get_settings


@dataclass(frozen=True)
class AuthContext:
    tenant_id: str | None
    is_admin: bool


def _extract_token(x_api_key: str | None, authorization: str | None) -> str | None:
    if x_api_key:
        return x_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


async def get_auth_context(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> AuthContext:
    """Resolve AuthContext from API key or tenant key map."""
    settings = get_settings()
    token = _extract_token(x_api_key, authorization)

    # Multi-tenant key lookup if configured
    if token and settings.pulse_tenant_keys:
        for key, tenant in settings.pulse_tenant_keys.items():
            if hmac.compare_digest(token, key):
                return AuthContext(tenant_id=tenant, is_admin=False)

    # Admin key check
    admin_key = settings.effective_admin_key
    if admin_key:
        if token and hmac.compare_digest(token, admin_key):
            return AuthContext(tenant_id=None, is_admin=True)
        consumer_key = settings.pulse_api_key
        if consumer_key and token and hmac.compare_digest(token, consumer_key):
            return AuthContext(tenant_id="default", is_admin=False)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )

    # Local dev mode (no keys configured): full access
    return AuthContext(tenant_id=None, is_admin=True)


async def require_consumer_auth(
    auth: AuthContext = Depends(get_auth_context),
) -> AuthContext:
    return auth


async def require_admin_auth(
    auth: AuthContext = Depends(get_auth_context),
) -> AuthContext:
    if not auth.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin credentials required",
        )
    return auth


def assert_owner_access(auth: AuthContext, owner_id: str | None) -> None:
    """Enforce object-level ownership when a non-admin tenant is authenticated."""
    if auth.is_admin:
        return
    # Public/shared resources (owner_id is None) are readable by authenticated consumers,
    # while tenant-owned resources require matching tenant_id.
    if owner_id is not None and owner_id != auth.tenant_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this resource",
        )
