"""Evaluation benchmark and new ecosystem connector/lifecycle/semantic tests."""

import httpx
import pytest
from sqlalchemy import select

from app.ai.base import AIAnalysisResult, AIContext
from app.ai.deterministic import DeterministicFallbackProvider
from app.ai.embeddings import compute_embedding, cosine_similarity
from app.connectors import registry
from app.connectors.base import NormalizedEvent, SourceContext
from app.ingestion.engine import IngestionService
from app.models.intelligence import Opportunity
from app.models.organization import Organization, Source

BENCHMARK_CASES = [
    (
        "CVE-2026-9999: Critical remote code execution vulnerability in parser",
        "Security advisory: please upgrade immediately.",
        [],
        None,
        "security_advisory",
        "critical",
    ),
    (
        "Google Summer of Code 2027 Mentor Call",
        "We are seeking Python mentors for GSoC 2027.",
        [],
        None,
        "gsoc_2027",
        "high",
    ),
    (
        "[sympy/sympy#100] Good first issue: Fix typo in docs",
        "Beginner-friendly starter issue.",
        ["good first issue"],
        None,
        "newcomer_task",
        "high",
    ),
    (
        "[python/cpython#500] Breaking change: deprecate legacy C API",
        "Maintainer consensus reached.",
        [],
        "MEMBER",
        "maintainer_decision",
        "high",
    ),
    (
        "Bump ruff from 0.7.0 to 0.7.1",
        "Automated dependency update.",
        [],
        "dependabot[bot]",
        "low_signal",
        "low",
    ),
]


@pytest.mark.asyncio
async def test_ai_classification_evaluation_benchmark():
    provider = DeterministicFallbackProvider()
    ctx = AIContext(
        organization_id="bench", organization_name="BenchOrg", source_type="github_issues"
    )

    cat_hits = 0
    urg_hits = 0
    for idx, (title, body, labels, author_or_assoc, expected_cat, expected_urg) in enumerate(
        BENCHMARK_CASES
    ):
        meta = {"labels": labels}
        author = None
        if author_or_assoc in {"OWNER", "MEMBER", "COLLABORATOR"}:
            meta["author_association"] = author_or_assoc
        else:
            author = author_or_assoc

        ev = NormalizedEvent(
            external_item_id=f"bench:{idx}",
            source_id=1,
            organization_id="bench",
            event_type="issue",
            title=title,
            body=body,
            author=author,
            source_url=f"https://example.org/{idx}",
            raw_metadata=meta,
        )
        res = await provider.analyze_event(ev, ctx)
        assert isinstance(res, AIAnalysisResult)
        if res.primary_category == expected_cat:
            cat_hits += 1
        if res.urgency == expected_urg:
            urg_hits += 1

    assert cat_hits / len(BENCHMARK_CASES) >= 0.8
    assert urg_hits / len(BENCHMARK_CASES) >= 0.8


@pytest.mark.asyncio
async def test_embeddings_similarity_and_pypi_ghsa_connectors():
    v1, mode = await compute_embedding("Python FastAPI async web framework", allow_remote=False)
    v2, _ = await compute_embedding("FastAPI async Python API server", allow_remote=False)
    v3, _ = await compute_embedding("Cooking pasta with tomato sauce", allow_remote=False)
    assert mode == "deterministic"
    assert cosine_similarity(v1, v2) > cosine_similarity(v1, v3)

    pypi = registry.get("pypi_releases")
    ctx_p = SourceContext(
        source_id=1,
        organization_id="tiangolo",
        source_type="pypi_releases",
        name="FastAPI PyPI",
        config={"package": "fastapi"},
    )
    ev_p = pypi.normalize(
        {
            "package": "fastapi",
            "version": "0.115.0",
            "summary": "FastAPI framework",
            "project_url": "https://pypi.org/project/fastapi/0.115.0/",
        },
        ctx_p,
    )
    assert ev_p.external_item_id == "pypi:fastapi:0.115.0"

    ghsa = registry.get("github_security_advisories")
    ctx_g = SourceContext(
        source_id=2,
        organization_id="tiangolo",
        source_type="github_security_advisories",
        name="FastAPI GHSA",
        config={"repository": "fastapi/fastapi"},
    )
    ev_g = ghsa.normalize(
        {
            "ghsa_id": "GHSA-1234",
            "cve_id": "CVE-2026-1234",
            "severity": "critical",
            "summary": "Header injection",
            "description": "Upgrade to patched release.",
        },
        ctx_g,
    )
    assert ev_g.external_item_id == "github:ghsa:GHSA-1234"


@pytest.mark.asyncio
async def test_opportunity_lifecycle_auto_closes_when_upstream_pr_or_issue_closes(
    client, db_session
):
    org = Organization(id="life-org", name="LifeOrg")
    db_session.add(org)
    src = Source(
        organization_id="life-org",
        name="LifeOrg Issues",
        source_type="github_issues",
        config_json={"repository": "life/repo"},
    )
    db_session.add(src)
    await db_session.flush()

    issue_state = "open"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "id": 777,
                    "number": 77,
                    "title": "Good first issue: Add unit test",
                    "body": "Help wanted for Python unit test.",
                    "state": issue_state,
                    "html_url": "https://github.com/life/repo/issues/77",
                    "labels": [{"name": "good first issue"}],
                    "user": {"login": "dev"},
                    "created_at": "2026-12-01T00:00:00Z",
                    "updated_at": "2026-12-01T00:00:00Z",
                }
            ],
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_client:
        await IngestionService().run_sync(db_session, http_client=mock_client)
        opp = (await db_session.execute(select(Opportunity))).scalar_one()
        assert opp.status in ("active", "discovered")

        # Now upstream issue closes
        issue_state = "closed"
        await IngestionService().run_sync(db_session, http_client=mock_client)
        await db_session.refresh(opp)
        assert opp.status == "closed"

    health_resp = await client.get("/api/v1/organizations/life-org/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["closed_opportunities"] == 1
