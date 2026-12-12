"""Shared pytest fixtures for OpenSource Pulse tests."""

import os
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient

os.environ["ENVIRONMENT"] = "test"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["AI_PROVIDER"] = "deterministic"
os.environ["SSRF_PROTECTION_ENABLED"] = "true"

from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, get_session_factory, reset_db_engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture
async def db_session(tmp_path):
    """Provide a clean per-test SQLite async database."""
    db_file = tmp_path / "test_opensource_pulse.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["DATABASE_URL"] = db_url
    get_settings.cache_clear()
    reset_db_engine(db_url)

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    async with factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture
async def client(db_session) -> AsyncIterator[AsyncClient]:
    """Async HTTP test client bound to FastAPI app with clean test DB."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
