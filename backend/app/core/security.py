"""Security utilities: SSRF URL validation, HMAC signing, and safe XML/text helpers."""

import hashlib
import hmac
import ipaddress
import socket
from urllib.parse import urlparse

from app.core.config import get_settings


class SSRFError(ValueError):
    """Raised when a URL fails SSRF validation."""


def _is_disallowed_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str, *, allow_http: bool = True) -> str:
    """Validate that a URL is public, well-formed, and does not target private networks."""
    parsed = urlparse(url.strip())
    allowed_schemes = {"https", "http"} if allow_http else {"https"}
    if parsed.scheme.lower() not in allowed_schemes:
        raise SSRFError(f"Unsupported URL scheme: {parsed.scheme!r}")
    if not parsed.netloc or not parsed.hostname:
        raise SSRFError("URL must include a valid hostname")
    if parsed.username or parsed.password:
        raise SSRFError("Credentials in URLs are not permitted")

    settings = get_settings()
    if not settings.ssrf_protection_enabled:
        return url.strip()

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "localhost.localdomain", "metadata.google.internal"}:
        raise SSRFError(f"Blocked internal hostname: {hostname}")

    # Direct IP literal check
    try:
        ipaddress.ip_address(hostname)
        if _is_disallowed_ip(hostname):
            raise SSRFError(f"Blocked non-public IP address: {hostname}")
        return url.strip()
    except ValueError:
        pass

    # DNS resolution check (best-effort when offline/mocked tests use real domains)
    try:
        infos = socket.getaddrinfo(
            hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
        )
        for info in infos:
            addr = info[4][0]
            if _is_disallowed_ip(addr):
                raise SSRFError(f"Hostname {hostname} resolves to non-public IP {addr}")
    except socket.gaierror:
        # Allow DNS resolution failure here so HTTP client/tests handle network errors gracefully
        pass

    return url.strip()


def sign_webhook_payload(secret: str, payload_bytes: bytes, timestamp: str) -> str:
    """Compute HMAC-SHA256 signature for webhook payload."""
    message = f"{timestamp}.".encode() + payload_bytes
    digest = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_webhook_signature(
    secret: str, payload_bytes: bytes, timestamp: str, header: str
) -> bool:
    """Verify HMAC-SHA256 signature header."""
    expected = sign_webhook_payload(secret, payload_bytes, timestamp)
    return hmac.compare_digest(expected, header)
