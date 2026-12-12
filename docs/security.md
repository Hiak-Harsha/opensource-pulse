# Security & Compliance

## Data Collection Compliance
- Only official public APIs and explicitly configured public feeds are supported (Discourse JSON, GitHub REST/GraphQL, RSS/Atom/JSON Feed).
- No authentication bypass, no scraping of restricted content, no automated public posting.

## Application Protections
- **SSRF Protection**: `validate_public_url()` blocks loopback, private, link-local, multicast, reserved, and cloud metadata IPs/hostnames on configurable sources and webhook targets.
- **XXE Protection**: XML feeds are parsed exclusively with `defusedxml.ElementTree`.
- **Prompt Injection Defense**: Untrusted source text is wrapped in `<UNTRUSTED_SOURCE_DATA>` delimiters with explicit system instructions to treat it strictly as data. Output is strictly validated with Pydantic (`AIAnalysisResult`).
- **Authentication**: Optional consumer `SENTINEL_API_KEY` and admin `SENTINEL_ADMIN_KEY` using constant-time `hmac.compare_digest`.
- **Webhook Integrity**: Outbound webhooks are signed with HMAC-SHA256 (`X-Sentinel-Signature`).
- **Secrets**: Loaded from environment variables only; `.env` is excluded via `.gitignore`.
