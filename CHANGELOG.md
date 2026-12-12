# Changelog

## [0.1.0] - 2026-12-12

### Added
- Modular monolith backend on FastAPI, SQLAlchemy 2.0 (SQLite + PostgreSQL), and Alembic migrations.
- Formal `BaseConnector` framework with `DiscourseConnector`, `GitHubDiscussionsConnector` (GraphQL), `GitHubReleasesConnector`, `GitHubIssuesConnector`, `WebFeedConnector` (RSS/Atom/JSON Feed with `defusedxml`), and `OfficialGSoCAnnouncementConnector`.
- Async ingestion engine with bounded concurrency, per-source locking, ETag/Last-Modified caching, exponential backoff with jitter, circuit breaking, and DB-level deduplication.
- `EventVersion` change detection using normalized SHA-256 content hashes.
- Provider-independent AI engine (`OllamaProvider` default + `OpenAICompatibleProvider` + `DeterministicFallbackProvider`), prompt-injection delimiters, and explainable composite scoring.
- Versioned REST API (`/api/v1/*`) with cursor pagination, digest, search, feedback, and HMAC-SHA256 signed outbound webhooks.
- React + TypeScript + Vite dashboard with dark/light mode.
- Docker Compose deployment and comprehensive automated test suite.
