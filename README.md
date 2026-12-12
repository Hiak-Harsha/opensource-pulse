# OSS Community Sentinel

**API-first Open Source Community Intelligence Platform**

OSS Community Sentinel continuously monitors legitimate public information from open-source organizations, developer communities, and official GSoC-related feeds—transforming fragmented community activity into structured, prioritized, actionable intelligence.

---

## Key Capabilities

- **Connector-Driven Ingestion**: Official public Discourse JSON endpoints, GitHub REST (Releases, Issues) & GraphQL (Discussions), RSS/Atom/JSON Web Feeds, and Official GSoC Announcement Feeds.
- **Async & Idempotent Sync**: `httpx.AsyncClient` with bounded concurrency, per-source locking, ETag/Last-Modified conditional caching, exponential backoff with jitter, circuit breaking, and DB-level `UNIQUE(source_id, external_item_id)` deduplication.
- **Change Intelligence**: Normalized SHA-256 content hashing and `EventVersion` history tracking (`new`, `modified`, `unchanged`).
- **Provider-Independent AI + Deterministic Fallback**: Defaults to local **Ollama** (`llama3.2:latest`) with strict Pydantic schema validation, prompt-injection delimiters, and an always-available deterministic rule engine fallback when Ollama is offline.
- **Opportunity Detection & Explainable Ranking**: Extracts newcomer tasks, mentorship calls, GSoC announcements, and release triage opportunities with transparent component score breakdowns.
- **Versioned REST API (`/api/v1`) & Webhooks**: Cursor-paginated signals, digest endpoints, feedback loop, and HMAC-SHA256 signed outbound webhooks for downstream consumers like **GSoC Navigator OS**.
- **React + TypeScript + Vite Dashboard**: Dark/light mode developer UI for Signals, Opportunities, Organizations & Sources, Digest, and System Monitoring.

---

## Architecture

```text
External Public Sources (Discourse JSON, GitHub REST/GraphQL, RSS/Atom/JSON, Official GSoC)
        │  httpx.AsyncClient (6s timeout, SSRF guard, ETag/Last-Modified)
        ▼
Connector & Async Ingestion Layer (BaseConnector, Semaphore, per-source Lock, Retries)
        │  NormalizedEvent + SHA-256 Content Hash Diff
        ▼
Intelligence & AI Engine (Deterministic Fallback + OllamaProvider + Explainable Ranking)
        │
        ▼
SQLAlchemy 2.0 + Alembic Persistence (SQLite default / PostgreSQL production)
        │
        ├──► Versioned REST API (/api/v1/*) + OpenAPI (/docs)
        ├──► React + TypeScript + Vite Dashboard
        └──► Outbound HMAC Webhooks -> GSoC Navigator OS
```

---

## Quick Start (Local Development — No Docker Required)

### Prerequisites
- Python 3.11+ (tested on Python 3.14.3)
- Node.js 18+ (tested on Node.js v24.18.0)
- Optional: [Ollama](https://ollama.com) with `ollama pull llama3.2:latest` (if offline, Sentinel automatically uses deterministic fallback)

### 1. Environment Setup
```powershell
Copy-Item .env.example .env
```

### 2. Backend Setup & Database Migration
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -e ".[dev]"
.\.venv\Scripts\alembic.exe upgrade head
```

Seed example organizations (optional):
```powershell
.\.venv\Scripts\python.exe ..\scripts\seed_config.py ..\config\organizations.example.yaml
```

Start the backend API server:
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
OpenAPI documentation is available at `http://localhost:8000/docs`.

### 3. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Docker Compose Deployment (PostgreSQL + Backend + Frontend)

```powershell
cd deployment
docker compose up --build
```
- Backend API: `http://localhost:8000`
- Frontend UI: `http://localhost:3000`

---

## Running Tests & Linting

```powershell
# Backend tests + linter
cd backend
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\ruff.exe check app tests

# Frontend tests + build
cd frontend
npm test
npm run build
```

---

## API Usage Examples

```bash
# Health check
curl http://localhost:8000/api/v1/health

# Trigger sync
curl -X POST http://localhost:8000/api/v1/sync -H "Content-Type: application/json" -d "{}"

# Query high-urgency signals
curl "http://localhost:8000/api/v1/signals?min_urgency=high&limit=10"

# Daily intelligence digest
curl http://localhost:8000/api/v1/digest/daily
```

---

## License

MIT License — see [LICENSE](LICENSE).
