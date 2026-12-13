"""API endpoint tests for OpenSource Pulse REST API v1."""

import os

import pytest

from app.core.config import get_settings
from app.models.event import Event
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source


@pytest.mark.asyncio
async def test_health_and_dashboard_stats(client):
    r1 = await client.get("/api/health")
    assert r1.status_code == 200
    assert r1.json()["status"] == "ok"
    assert "X-Request-ID" in r1.headers

    r2 = await client.get("/api/v1/health")
    assert r2.status_code == 200
    assert "discourse" in r2.json()["connectors_registered"]

    stats = await client.get("/api/v1/dashboard/stats")
    assert stats.status_code == 200
    assert stats.json()["organizations_monitored"] == 0


@pytest.mark.asyncio
async def test_organizations_and_sources_crud(client):
    # Create org
    r = await client.post(
        "/api/v1/organizations",
        json={
            "id": "cern-hsf",
            "name": "CERN HSF",
            "website": "https://hepsoftwarefoundation.org",
            "tags": ["gsoc", "c++"],
        },
    )
    assert r.status_code == 201
    assert r.json()["id"] == "cern-hsf"

    # Create valid source
    s = await client.post(
        "/api/v1/sources",
        json={
            "organization_id": "cern-hsf",
            "name": "HSF Feed",
            "source_type": "web_feed",
            "config_json": {"url": "https://hepsoftwarefoundation.org/feed.xml"},
            "polling_interval": 600,
        },
    )
    assert s.status_code == 201
    source_id = s.json()["id"]

    # Reject SSRF source URL
    bad = await client.post(
        "/api/v1/sources",
        json={
            "organization_id": "cern-hsf",
            "name": "Bad SSRF Feed",
            "source_type": "web_feed",
            "config_json": {"url": "http://127.0.0.1:9000/secret"},
        },
    )
    assert bad.status_code == 422

    # Soft delete source
    d = await client.delete(f"/api/v1/sources/{source_id}")
    assert d.status_code == 204
    g = await client.get(f"/api/v1/sources/{source_id}")
    assert g.status_code == 404


@pytest.mark.asyncio
async def test_signals_filtering_pagination_digest_search_and_feedback(client, db_session):
    org = Organization(id="sympy", name="SymPy", website="https://sympy.org")
    db_session.add(org)
    src = Source(
        organization_id="sympy",
        name="SymPy Issues",
        source_type="github_issues",
        config_json={"repository": "sympy/sympy"},
    )
    db_session.add(src)
    await db_session.flush()

    created_sigs = []
    for i in range(5):
        ev = Event(
            source_id=src.id,
            organization_id="sympy",
            external_item_id=f"issue:{i}",
            event_type="issue",
            title=f"Good first issue #{i}: Python parser",
            body="Help wanted for Python contributors.",
            source_url=f"https://github.com/sympy/sympy/issues/{i}",
            content_hash=f"hash_{i}",
        )
        db_session.add(ev)
        await db_session.flush()
        sig = Signal(
            event_id=ev.id,
            organization_id="sympy",
            primary_category="newcomer_task" if i % 2 == 0 else "gsoc_2027",
            categories=["newcomer_task"],
            urgency="high" if i < 3 else "low",
            relevance_score=0.85,
            confidence=0.8,
            actionability_score=0.9,
            composite_score=0.85,
            score_breakdown={"relevance": 0.85},
            summary_bullets=["Starter task available"],
            next_action="Comment on issue",
            required_skills=["Python"],
            evidence=["Label: good first issue"],
            processing_mode="deterministic",
            ai_provider="deterministic",
        )
        db_session.add(sig)
        await db_session.flush()
        created_sigs.append(sig)

    opp = Opportunity(
        organization_id="sympy",
        signal_id=created_sigs[0].id,
        title="Python Parser Starter Task",
        description="Beginner friendly issue",
        opportunity_type="newcomer_task",
        source_url="https://github.com/sympy/sympy/issues/0",
        required_skills=["Python"],
        difficulty_estimate="beginner",
        confidence=0.8,
        composite_score=0.88,
        score_breakdown={"relevance": 0.85},
        recommended_action="Open a PR",
        status="active",
    )
    db_session.add(opp)
    await db_session.commit()

    # Cursor pagination
    page1 = await client.get("/api/v1/signals?limit=2&min_urgency=high")
    assert page1.status_code == 200
    body1 = page1.json()
    assert len(body1["items"]) == 2
    assert body1["next_cursor"] is not None
    assert body1["total_matching"] == 3

    page2 = await client.get(
        f"/api/v1/signals?limit=2&min_urgency=high&cursor={body1['next_cursor']}"
    )
    assert len(page2.json()["items"]) == 1

    # Search with dedup
    srch = await client.get("/api/v1/search?q=Python")
    assert srch.status_code == 200
    assert len(srch.json()["signals"]) == 5

    # Skill-matched opportunity ranking
    opps_ranked = await client.get("/api/v1/opportunities?skills=Python")
    assert opps_ranked.status_code == 200
    assert len(opps_ranked.json()) == 1
    assert "skill_match" in opps_ranked.json()[0]["score_breakdown"]
    assert opps_ranked.json()[0]["score_breakdown"]["skill_match"] == 1.0

    # Feedback
    fb = await client.post(
        "/api/v1/feedback",
        json={
            "signal_id": created_sigs[0].id,
            "feedback_type": "incorrect_urgency",
            "expected_value": "medium",
            "comment": "Not urgent",
        },
    )
    assert fb.status_code == 201


@pytest.mark.asyncio
async def test_api_key_authentication_enforcement(client):
    os.environ["PULSE_API_KEY"] = "secret-consumer-key"
    get_settings.cache_clear()
    try:
        unauth = await client.get("/api/v1/organizations")
        assert unauth.status_code == 401

        auth = await client.get(
            "/api/v1/organizations",
            headers={"X-API-Key": "secret-consumer-key"},
        )
        assert auth.status_code == 200
    finally:
        os.environ.pop("PULSE_API_KEY", None)
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_bola_object_level_tenancy_enforcement(client, db_session):
    """Verify tenant-owned resources cannot be accessed by a different tenant key."""
    os.environ["PULSE_TENANT_KEYS"] = '{"key-tenant-a": "tenant-a", "key-tenant-b": "tenant-b"}'
    get_settings.cache_clear()
    try:
        org_a = Organization(id="org-a", name="Org A", owner_id="tenant-a")
        db_session.add(org_a)
        await db_session.flush()
        src_a = Source(
            organization_id="org-a",
            name="Feed A",
            source_type="web_feed",
            config_json={"url": "https://example.org/a.xml"},
        )
        db_session.add(src_a)
        await db_session.commit()

        # Tenant A can read its own org and source
        ok_org = await client.get(
            "/api/v1/organizations/org-a", headers={"X-API-Key": "key-tenant-a"}
        )
        assert ok_org.status_code == 200
        ok_src = await client.get(
            f"/api/v1/sources/{src_a.id}", headers={"X-API-Key": "key-tenant-a"}
        )
        assert ok_src.status_code == 200

        # Tenant B is blocked with 403 Forbidden (BOLA protection)
        bad_org = await client.get(
            "/api/v1/organizations/org-a", headers={"X-API-Key": "key-tenant-b"}
        )
        assert bad_org.status_code == 403
        bad_src = await client.get(
            f"/api/v1/sources/{src_a.id}", headers={"X-API-Key": "key-tenant-b"}
        )
        assert bad_src.status_code == 403
    finally:
        os.environ.pop("PULSE_TENANT_KEYS", None)
        get_settings.cache_clear()
