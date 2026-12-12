"""Reliability tests: partial failures, 304 caching, rate limits, malformed feeds, Ollama down."""

import httpx
import pytest
from sqlalchemy import select

from app.ai.engine import IntelligenceEngine
from app.ai.ollama_provider import OllamaProvider
from app.ingestion.engine import IngestionService
from app.models.event import Event
from app.models.organization import Organization, Source
from app.models.sync import SourceSyncState


@pytest.mark.asyncio
async def test_partial_connector_failure_and_304_caching(db_session):
    org = Organization(id="oss-org", name="OSS Org")
    db_session.add(org)
    s_ok = Source(
        organization_id="oss-org",
        name="Working Feed",
        source_type="web_feed",
        config_json={"url": "https://example.org/good.json"},
    )
    s_bad = Source(
        organization_id="oss-org",
        name="Broken XML Feed",
        source_type="web_feed",
        config_json={"url": "https://example.org/broken.xml"},
    )
    s_429 = Source(
        organization_id="oss-org",
        name="Rate Limited Discourse",
        source_type="discourse",
        config_json={"base_url": "https://forum.example.org"},
    )
    db_session.add_all([s_ok, s_bad, s_429])
    await db_session.commit()

    seen_etag = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal seen_etag
        url = str(request.url)
        if "good.json" in url:
            if request.headers.get("If-None-Match") == '"v1-etag"':
                seen_etag = True
                return httpx.Response(304)
            return httpx.Response(
                200,
                headers={"ETag": '"v1-etag"', "Content-Type": "application/feed+json"},
                json={
                    "version": "https://jsonfeed.org/version/1.1",
                    "items": [
                        {
                            "id": "item-1",
                            "title": "New release v2.0",
                            "url": "https://example.org/post/1",
                            "content_text": "Release notes.",
                        }
                    ],
                },
            )
        if "broken.xml" in url:
            return httpx.Response(200, text="<rss><broken>", headers={"Content-Type": "text/xml"})
        if "latest.json" in url:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(500)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        svc = IngestionService()
        run1 = await svc.run_sync(db_session, http_client=mock_client)
        assert run1.status == "partial_failure"
        assert run1.sources_succeeded == 1
        assert run1.sources_failed == 2
        assert run1.items_discovered == 1

        # Second sync sends ETag and receives 304 Not Modified
        run2 = await svc.run_sync(db_session, http_client=mock_client)
        assert seen_etag is True
        assert run2.items_discovered == 0

    bad_state = await db_session.get(SourceSyncState, s_bad.id)
    assert bad_state is not None
    assert bad_state.consecutive_failures == 2
    assert "Malformed feed payload" in (bad_state.error_details or "")


@pytest.mark.asyncio
async def test_ollama_offline_gracefully_falls_back_to_deterministic(db_session):
    org = Organization(id="org1", name="Org One")
    db_session.add(org)
    src = Source(
        organization_id="org1",
        name="Feed",
        source_type="web_feed",
        config_json={"url": "https://example.org/feed.json"},
    )
    db_session.add(src)
    await db_session.commit()

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "application/feed+json"},
            json={
                "items": [
                    {
                        "id": "g1",
                        "title": "Call for GSoC 2027 mentors",
                        "url": "https://example.org/gsoc",
                        "content_text": "We need Python mentors.",
                    }
                ]
            },
        )

    # Point Ollama to an unreachable port so is_available() returns False
    unreachable_ollama = OllamaProvider(base_url="http://127.0.0.1:59999", timeout_seconds=1.5)
    engine = IntelligenceEngine(primary_provider=unreachable_ollama)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        run = await IngestionService(intelligence_engine=engine).run_sync(
            db_session, http_client=mock_client
        )
        assert run.status == "completed"
        assert run.items_discovered == 1

    events = (await db_session.execute(select(Event))).scalars().all()
    assert len(events) == 1
