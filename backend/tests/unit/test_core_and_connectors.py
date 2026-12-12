"""Unit tests for connectors, hashing, AI schemas, deterministic fallback, and ranking."""

import pytest

from app.ai.base import AIAnalysisResult, AIContext
from app.ai.deterministic import DeterministicFallbackProvider
from app.connectors import registry
from app.connectors.base import NormalizedEvent, SourceContext
from app.core.security import (
    SSRFError,
    sign_webhook_payload,
    validate_public_url,
    verify_webhook_signature,
)
from app.intelligence.hashing import compute_content_hash, summarize_change
from app.intelligence.ranking import compute_explainable_score


def test_content_hash_normalizes_whitespace_and_html():
    h1 = compute_content_hash("Hello   World", "<p>Body   text</p>", "https://example.org/1")
    h2 = compute_content_hash("Hello World", "Body text", "https://example.org/1")
    assert h1 == h2


def test_summarize_change():
    s = summarize_change("Old Title", "New Title", 100, 150)
    assert "Title updated" in s
    assert "+50 chars" in s


def test_ssrf_blocks_private_and_localhost():
    with pytest.raises(SSRFError):
        validate_public_url("http://127.0.0.1:8000/admin")
    with pytest.raises(SSRFError):
        validate_public_url("http://169.254.169.254/latest/meta-data/")
    with pytest.raises(SSRFError):
        validate_public_url("ftp://example.org/file")
    assert validate_public_url("https://discuss.python.org") == "https://discuss.python.org"


def test_webhook_hmac_signature_roundtrip():
    payload = b'{"event":"signal.created"}'
    sig = sign_webhook_payload("secret-key", payload, "1700000000")
    assert verify_webhook_signature("secret-key", payload, "1700000000", sig)
    assert not verify_webhook_signature("wrong-key", payload, "1700000000", sig)


def test_connector_config_validation():
    discourse = registry.get("discourse")
    cfg = discourse.validate_config({"base_url": "https://discuss.python.org/"})
    assert cfg.base_url == "https://discuss.python.org"

    from pydantic import ValidationError

    gh = registry.get("github_issues")
    with pytest.raises(ValidationError):
        gh.validate_config({"repository": "invalid-repo-name"})


def test_discourse_and_github_normalization():
    discourse = registry.get("discourse")
    ctx = SourceContext(
        source_id=1,
        organization_id="psf",
        source_type="discourse",
        name="Python Discuss",
        config={"base_url": "https://discuss.python.org"},
    )
    ev = discourse.normalize(
        {
            "id": 42,
            "slug": "gsoc-2027-mentors",
            "title": "GSoC 2027 Mentors Needed",
            "excerpt": "We are looking for mentors.",
            "_author": "guido",
            "_base_url": "https://discuss.python.org",
            "created_at": "2026-12-01T10:00:00Z",
        },
        ctx,
    )
    assert ev.external_item_id == "discourse:topic:42"
    assert ev.source_url == "https://discuss.python.org/t/gsoc-2027-mentors/42"
    assert ev.author == "guido"


@pytest.mark.asyncio
async def test_deterministic_fallback_extracts_opportunity_and_valid_schema():
    provider = DeterministicFallbackProvider()
    event = NormalizedEvent(
        external_item_id="github:issue:101",
        source_id=1,
        organization_id="sympy",
        event_type="issue",
        title="[sympy/sympy#101] Good first issue: Fix Python solver bug",
        body="Help wanted for new contributors. Requires Python and pytest.",
        source_url="https://github.com/sympy/sympy/issues/101",
        raw_metadata={"labels": ["good first issue", "help wanted"], "repository": "sympy/sympy"},
    )
    ctx = AIContext(
        organization_id="sympy",
        organization_name="SymPy",
        source_type="github_issues",
    )
    res = await provider.analyze_event(event, ctx)
    assert isinstance(res, AIAnalysisResult)
    assert res.primary_category in ("newcomer_task", "contribution_opportunity")
    assert "Python" in res.required_skills
    assert len(res.opportunities) == 1

    score, breakdown = compute_explainable_score(
        relevance=res.relevance_score,
        urgency=res.urgency,
        actionability=res.actionability_score,
        source_reliability=0.9,
        confidence=res.confidence,
    )
    assert 0.0 <= score <= 1.0
    assert set(breakdown.keys()) == {
        "relevance",
        "urgency",
        "actionability",
        "source_reliability",
        "freshness",
        "confidence",
    }
