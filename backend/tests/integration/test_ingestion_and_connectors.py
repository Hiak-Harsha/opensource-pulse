"""Integration tests for mocked connectors, ingestion deduplication, change detection, and YAML config."""

import json
import os
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.ai.ollama_provider import OllamaProvider
from app.ingestion.engine import IngestionService
from app.models.event import Event, EventVersion
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source
from app.services.config_loader import export_organizations_yaml, import_organizations_yaml


@pytest.mark.asyncio
async def test_yaml_import_export_and_idempotency(db_session, tmp_path: Path):
    yaml_file = tmp_path / "orgs.yaml"
    yaml_file.write_text(
        """
organizations:
  - id: test-org
    name: Test Org
    website: https://example.org
    tags: [gsoc, python]
    sources:
      - name: Test Discourse
        type: discourse
        base_url: https://community.example.org
        polling_interval: 300
""",
        encoding="utf-8",
    )
    res1 = await import_organizations_yaml(db_session, yaml_file)
    assert res1["organizations_created"] == 1
    assert res1["sources_created"] == 1

    # Second import must not duplicate
    res2 = await import_organizations_yaml(db_session, yaml_file)
    assert res2["organizations_created"] == 0
    assert res2["sources_created"] == 0

    exported = await export_organizations_yaml(db_session)
    assert "test-org" in exported
    assert "https://community.example.org" in exported


@pytest.mark.asyncio
async def test_full_ingestion_with_mocked_connectors_and_change_detection(db_session):
    org = Organization(id="sympy", name="SymPy", website="https://sympy.org", tags=["gsoc"])
    db_session.add(org)
    s_disc = Source(
        organization_id="sympy",
        name="SymPy Discourse",
        source_type="discourse",
        config_json={"base_url": "https://community.example.org"},
    )
    s_rel = Source(
        organization_id="sympy",
        name="SymPy Releases",
        source_type="github_releases",
        config_json={"repository": "sympy/sympy"},
    )
    s_feed = Source(
        organization_id="sympy",
        name="SymPy Blog",
        source_type="web_feed",
        config_json={"url": "https://example.org/feed.xml"},
    )
    db_session.add_all([s_disc, s_rel, s_feed])
    await db_session.commit()

    topic_title = "GSoC 2027 Mentor Call"

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "latest.json" in url:
            return httpx.Response(
                200,
                headers={"ETag": '"disc-1"'},
                json={
                    "users": [{"id": 1, "username": "maintainer"}],
                    "topic_list": {
                        "topics": [
                            {
                                "id": 99,
                                "slug": "gsoc-2027-mentor-call",
                                "title": topic_title,
                                "excerpt": "Seeking Python mentors for GSoC 2027.",
                                "posters": [{"user_id": 1}],
                                "created_at": "2026-12-01T12:00:00Z",
                            }
                        ]
                    },
                },
            )
        if "/releases" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 5001,
                        "tag_name": "v1.14.0",
                        "name": "SymPy 1.14.0",
                        "body": "Major release.",
                        "html_url": "https://github.com/sympy/sympy/releases/tag/v1.14.0",
                        "published_at": "2026-12-02T10:00:00Z",
                        "author": {"login": "asmeurer"},
                    }
                ],
            )
        if "feed.xml" in url:
            rss = """<?xml version="1.0" encoding="UTF-8"?>
            <rss version="2.0"><channel><title>SymPy Blog</title>
            <item><guid>post-1</guid><title>Good first issue sprint</title>
            <link>https://example.org/blog/1</link>
            <description>Help wanted for newcomer tasks in Python.</description>
            <pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate></item>
            </channel></rss>"""
            return httpx.Response(200, text=rss, headers={"Content-Type": "application/rss+xml"})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        svc = IngestionService()
        run1 = await svc.run_sync(db_session, http_client=mock_client)
        assert run1.status == "completed"
        assert run1.sources_succeeded == 3
        assert run1.items_discovered == 3

        # Modify Discourse topic title -> should create EventVersion 2 without duplicating Event
        topic_title = "GSoC 2027 Mentor Call (Updated Deadline)"
        run2 = await svc.run_sync(db_session, http_client=mock_client)
        assert run2.items_discovered == 0
        assert run2.items_changed == 1
        assert run2.items_ignored == 2

    events = (await db_session.execute(select(Event))).scalars().all()
    assert len(events) == 3
    versions = (await db_session.execute(select(EventVersion))).scalars().all()
    assert len(versions) == 4  # 3 initial + 1 updated
    signals = (await db_session.execute(select(Signal))).scalars().all()
    assert len(signals) == 3
    opps = (await db_session.execute(select(Opportunity))).scalars().all()
    assert len(opps) >= 1


@pytest.mark.asyncio
async def test_mocked_github_graphql_discussions_connector(db_session):
    os.environ["GITHUB_TOKEN"] = "test-token"
    from app.core.config import get_settings

    get_settings.cache_clear()

    org = Organization(id="psf", name="PSF")
    db_session.add(org)
    src = Source(
        organization_id="psf",
        name="Discussions",
        source_type="github_discussions",
        config_json={"repository": "python/cpython"},
    )
    db_session.add(src)
    await db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/graphql"
        return httpx.Response(
            200,
            json={
                "data": {
                    "repository": {
                        "discussions": {
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": [
                                {
                                    "id": "D_123",
                                    "number": 10,
                                    "title": "PEP Discussion",
                                    "body": "Call for contributions in CPython docs.",
                                    "url": "https://github.com/python/cpython/discussions/10",
                                    "createdAt": "2026-12-01T00:00:00Z",
                                    "updatedAt": "2026-12-01T00:00:00Z",
                                    "author": {"login": "coredev"},
                                    "category": {"name": "Ideas"},
                                    "comments": {"totalCount": 3},
                                    "labels": {"nodes": [{"name": "help wanted"}]},
                                }
                            ],
                        }
                    }
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        run = await IngestionService().run_sync(db_session, http_client=mock_client)
        assert run.status == "completed"
        assert run.items_discovered == 1
    os.environ.pop("GITHUB_TOKEN", None)
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_ollama_provider_with_mocked_transport(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})
        if request.url.path == "/api/chat":
            return httpx.Response(
                200,
                json={
                    "message": {
                        "content": json.dumps(
                            {
                                "categories": ["gsoc_2027"],
                                "primary_category": "gsoc_2027",
                                "urgency": "high",
                                "relevance_score": 0.91,
                                "confidence": 0.88,
                                "actionability_score": 0.85,
                                "summary": ["GSoC 2027 announcement."],
                                "next_action": "Review organization ideas list.",
                                "required_skills": ["Python"],
                                "deadline": None,
                                "entities": [],
                                "opportunities": [],
                                "evidence": ["Explicitly mentions GSoC 2027"],
                                "reasoning_summary": "Official GSoC update.",
                            }
                        )
                    }
                },
            )
        return httpx.Response(404)

    orig_client = httpx.AsyncClient

    def patched_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return orig_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", patched_client)
    provider = OllamaProvider()
    assert await provider.is_available() is True

    from app.ai.base import AIContext
    from app.connectors.base import NormalizedEvent

    res = await provider.analyze_event(
        NormalizedEvent(
            external_item_id="1",
            source_id=1,
            organization_id="sympy",
            event_type="announcement",
            title="GSoC 2027",
            body="Join us for GSoC 2027",
            source_url="https://example.org",
        ),
        AIContext(organization_id="sympy", organization_name="SymPy", source_type="web_feed"),
    )
    assert res.primary_category == "gsoc_2027"
    assert res.urgency == "high"


@pytest.mark.asyncio
async def test_github_pull_requests_and_repo_activity_maintainer_decisions(db_session):
    org = Organization(id="sympy-pr", name="SymPy")
    db_session.add(org)
    s_pr = Source(
        organization_id="sympy-pr",
        name="SymPy PRs",
        source_type="github_pull_requests",
        config_json={"repository": "sympy/sympy"},
    )
    s_act = Source(
        organization_id="sympy-pr",
        name="SymPy Activity",
        source_type="github_repo_activity",
        config_json={"repository": "sympy/sympy"},
    )
    db_session.add_all([s_pr, s_act])
    await db_session.commit()

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/pulls" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "id": 9001,
                        "number": 27001,
                        "title": "Breaking change: deprecate legacy solver API",
                        "body": "Maintainer consensus reached.",
                        "state": "closed",
                        "merged_at": "2026-12-10T10:00:00Z",
                        "created_at": "2026-12-09T10:00:00Z",
                        "updated_at": "2026-12-10T10:00:00Z",
                        "html_url": "https://github.com/sympy/sympy/pull/27001",
                        "user": {"login": "core-maintainer"},
                        "labels": [{"name": "breaking change"}],
                        "base": {"ref": "master"},
                        "requested_reviewers": [],
                    }
                ],
            )
        if "/events" in url:
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "ev_100",
                        "type": "PullRequestReviewEvent",
                        "actor": {"login": "lead-maintainer"},
                        "created_at": "2026-12-10T11:00:00Z",
                        "payload": {
                            "action": "created",
                            "pull_request": {
                                "number": 27002,
                                "title": "Add fast matrix inverse",
                                "html_url": "https://github.com/sympy/sympy/pull/27002",
                            },
                            "review": {
                                "state": "changes_requested",
                                "author_association": "MEMBER",
                                "body": "Please add regression tests before we merge.",
                                "html_url": "https://github.com/sympy/sympy/pull/27002#pullrequestreview-1",
                            },
                        },
                    }
                ],
            )
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        run = await IngestionService().run_sync(db_session, http_client=mock_client)
        assert run.status == "completed"
        assert run.items_discovered == 2

    signals = (await db_session.execute(select(Signal))).scalars().all()
    assert len(signals) == 2
    assert all(s.primary_category == "maintainer_decision" for s in signals)
    assert all(s.urgency == "high" for s in signals)
