# Architecture Overview

OSS Community Sentinel is implemented as a **modular monolith** with strict internal boundaries so ingestion, AI enrichment, scheduling, and API serving can be extracted into separate workers later without rewriting domain logic.

## Layers

1. **Connectors (`app/connectors/`)**: `BaseConnector` interface with `DiscourseConnector`, `GitHubReleasesConnector`, `GitHubIssuesConnector`, `GitHubDiscussionsConnector` (GraphQL), `WebFeedConnector` (RSS/Atom/JSON), and `OfficialGSoCAnnouncementConnector`.
2. **Ingestion Engine (`app/ingestion/`)**: Concurrent HTTP fetching via `httpx.AsyncClient` with `asyncio.Semaphore`, per-source `asyncio.Lock`, exponential backoff with jitter, ETag/Last-Modified conditional requests, and sequential transactional persistence.
3. **Intelligence & AI (`app/intelligence/`, `app/ai/`)**: Normalized SHA-256 content hashing, `EventVersion` change history, `BaseAIProvider` (`OllamaProvider` default, `OpenAICompatibleProvider` optional, `DeterministicFallbackProvider` always-on), and transparent explainable scoring.
4. **Persistence (`app/models/`, `app/db/`, `migrations/`)**: SQLAlchemy 2.0 + Alembic supporting SQLite (default) and PostgreSQL (`DATABASE_URL`).
5. **API & Integrations (`app/api/`, `app/services/`)**: Versioned REST API (`/api/v1/*`), OpenAPI docs, cursor pagination, and HMAC-SHA256 signed outbound webhooks.
6. **Scheduler (`app/scheduling/`)**: APScheduler periodic sync + webhook dispatch with graceful shutdown.
