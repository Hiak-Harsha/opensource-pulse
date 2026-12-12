"""Explainable composite ranking for signals and opportunities."""

from datetime import UTC, datetime

URGENCY_SCORES: dict[str, float] = {
    "critical": 1.0,
    "high": 0.82,
    "medium": 0.55,
    "low": 0.25,
}


def compute_freshness_score(published_at: datetime | None, now: datetime | None = None) -> float:
    """Compute exponential-style freshness decay in [0.1, 1.0]."""
    if published_at is None:
        return 0.6
    ref = now or datetime.now(UTC)
    pub = published_at if published_at.tzinfo else published_at.replace(tzinfo=UTC)
    age_days = max(0.0, (ref - pub).total_seconds() / 86400.0)
    if age_days <= 1.0:
        return 1.0
    if age_days <= 7.0:
        return 0.85
    if age_days <= 30.0:
        return 0.6
    if age_days <= 90.0:
        return 0.35
    return 0.15


def compute_skill_match_score(required_skills: list[str], user_skills: list[str]) -> float:
    """Compute normalized overlap between a developer's skills and opportunity requirements."""
    if not user_skills:
        return 0.0
    if not required_skills:
        return 0.5
    req = {s.strip().lower() for s in required_skills if s.strip()}
    usr = {s.strip().lower() for s in user_skills if s.strip()}
    if not req:
        return 0.5
    overlap = len(req & usr)
    return round(min(1.0, overlap / len(req)), 3)


def compute_explainable_score(
    *,
    relevance: float,
    urgency: str,
    actionability: float,
    source_reliability: float,
    confidence: float,
    published_at: datetime | None = None,
    required_skills: list[str] | None = None,
    user_skills: list[str] | None = None,
) -> tuple[float, dict[str, float]]:
    """Compute weighted composite score and expose every component."""
    urgency_val = URGENCY_SCORES.get(urgency, 0.4)
    freshness = compute_freshness_score(published_at)

    weights = {
        "relevance": 0.28,
        "urgency": 0.22,
        "actionability": 0.20,
        "source_reliability": 0.10,
        "freshness": 0.10,
        "confidence": 0.10,
    }
    components = {
        "relevance": round(relevance, 3),
        "urgency": round(urgency_val, 3),
        "actionability": round(actionability, 3),
        "source_reliability": round(source_reliability, 3),
        "freshness": round(freshness, 3),
        "confidence": round(confidence, 3),
    }

    if user_skills:
        skill_score = compute_skill_match_score(required_skills or [], user_skills)
        # Re-weight slightly to include explicit 15% skill_match boost
        weights = {k: v * 0.85 for k, v in weights.items()}
        weights["skill_match"] = 0.15
        components["skill_match"] = skill_score

    composite = sum(components[k] * weights[k] for k in weights)
    return round(composite, 4), components
