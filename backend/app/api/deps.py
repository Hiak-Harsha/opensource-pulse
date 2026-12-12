"""API dependencies for authentication and authorization."""

import hmac

from fastapi import Header, HTTPException, status

from app.core.config import get_settings


async def require_consumer_auth(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    """Validate consumer API key when SENTINEL_API_KEY is configured."""
    settings = get_settings()
    expected = settings.sentinel_api_key
    if not expected:
        return
    token = x_api_key
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )


async def require_admin_auth(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    """Validate admin API key when SENTINEL_ADMIN_KEY or SENTINEL_API_KEY is configured."""
    settings = get_settings()
    expected = settings.effective_admin_key
    if not expected:
        return
    token = x_api_key
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin credentials required",
        )
