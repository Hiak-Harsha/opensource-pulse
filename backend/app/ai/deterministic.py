"""Always-available deterministic classification and opportunity extraction fallback."""

import re

from app.ai.base import (
    AIAnalysisResult,
    AIContext,
    BaseAIProvider,
    ExtractedEntity,
    ExtractedOpportunityItem,
    RelevanceCategory,
    UrgencyLevel,
)
from app.connectors.base import NormalizedEvent

SKILL_KEYWORDS: dict[str, list[str]] = {
    "Python": ["python", "pytest", "fastapi", "django", "sympy", "cpython", "pip"],
    "TypeScript": ["typescript", "tsx", "react", "vite", "node"],
    "JavaScript": ["javascript", "js", "npm"],
    "Rust": ["rust", "cargo", "rustc"],
    "Go": ["golang", "go.mod"],
    "C++": ["c++", "cmake", "clang"],
    "Docker": ["docker", "container", "compose"],
    "SQL": ["sql", "postgres", "sqlite", "alembic"],
    "Documentation": ["docs", "documentation", "readme", "tutorial", "guide"],
}

CATEGORY_RULES: list[tuple[RelevanceCategory, list[str], float, UrgencyLevel]] = [
    (
        "security_advisory",
        ["cve-", "security advisory", "vulnerability", "exploit"],
        0.95,
        "critical",
    ),
    ("gsoc_2027", ["gsoc", "google summer of code", "gsoc 2027", "summer of code"], 0.92, "high"),
    ("mentor_call", ["mentor", "mentorship", "mentors needed", "office hours"], 0.88, "high"),
    ("policy_update", ["policy", "eligibility", "guideline", "deadline", "timeline"], 0.85, "high"),
    (
        "newcomer_task",
        ["good first issue", "good-first-issue", "easy to fix", "starter issue", "beginner"],
        0.86,
        "high",
    ),
    (
        "contribution_opportunity",
        [
            "help wanted",
            "contributors needed",
            "call for contributions",
            "looking for contributors",
        ],
        0.84,
        "medium",
    ),
    (
        "release_triage",
        ["release candidate", "rc1", "rc2", "release triage", "regression", "alpha", "beta"],
        0.78,
        "medium",
    ),
    (
        "maintainer_decision",
        [
            "breaking change",
            "deprecated",
            "deprecation",
            "won't fix",
            "wontfix",
            "consensus",
            "decided to",
            "approved",
            "changes_requested",
            "maintainer",
            "closing in favor of",
        ],
        0.87,
        "high",
    ),
    (
        "pr_review_needed",
        ["needs review", "needs tests", "ready for review", "review requested", "please review"],
        0.82,
        "medium",
    ),
    (
        "community_meeting",
        ["community meeting", "town hall", "weekly sync", "community call"],
        0.72,
        "medium",
    ),
    (
        "project_announcement",
        ["announcing", "announcement", "released", "v1.", "v2.", "v3."],
        0.70,
        "medium",
    ),
    ("technical_discussion", ["rfc", "proposal", "architecture", "design doc"], 0.65, "low"),
]


class DeterministicFallbackProvider(BaseAIProvider):
    """Rule-based intelligence provider used when LLM is unavailable or disabled."""

    provider_name = "deterministic"
    model_name = "rules-v1"

    async def is_available(self) -> bool:
        return True

    async def analyze_event(
        self,
        event: NormalizedEvent,
        context: AIContext,
    ) -> AIAnalysisResult:
        labels = [str(x).lower() for x in (event.raw_metadata.get("labels") or [])]
        text = f"{event.title} {event.body} {' '.join(labels)}".lower()
        author_lower = (event.author or "").lower()
        is_bot = any(
            bot in author_lower
            for bot in (
                "dependabot",
                "renovate",
                "github-actions",
                "codecov",
                "pre-commit-ci",
                "[bot]",
            )
        )

        matched_categories: list[RelevanceCategory] = []
        best_relevance = 0.35
        best_urgency: UrgencyLevel = "low"
        evidence: list[str] = []

        if is_bot:
            matched_categories.append("low_signal")
            best_relevance = 0.25
            best_urgency = "low"
            evidence.append(f"Automated bot activity ({event.author})")
        else:
            for cat, keywords, rel, urg in CATEGORY_RULES:
                hits = [kw for kw in keywords if kw in text]
                if hits:
                    matched_categories.append(cat)
                    evidence.extend(f"Matched keyword '{h}' for {cat}" for h in hits[:2])
                    if rel > best_relevance:
                        best_relevance = rel
                        best_urgency = urg

        if event.event_type == "release" and "project_announcement" not in matched_categories:
            matched_categories.append("project_announcement")
            best_relevance = max(best_relevance, 0.65)
            evidence.append("Source event_type is release")

        assoc = str(event.raw_metadata.get("author_association") or "").upper()
        if assoc in {"OWNER", "MEMBER", "COLLABORATOR"}:
            if "maintainer_decision" in matched_categories:
                matched_categories.remove("maintainer_decision")
            matched_categories.insert(0, "maintainer_decision")
            best_relevance = max(best_relevance, 0.86)
            best_urgency = "high" if best_urgency in ("low", "medium") else best_urgency
            evidence.append(f"Maintainer activity ({assoc})")

        if event.event_type == "pull_request" and event.raw_metadata.get("merged"):
            if "maintainer_decision" not in matched_categories:
                matched_categories.append("maintainer_decision")
            best_relevance = max(best_relevance, 0.80)
            best_urgency = "high" if best_urgency == "low" else best_urgency
            evidence.append("Pull request merged")

        if event.event_type == "pull_request" and event.raw_metadata.get("requested_reviewers"):
            if "pr_review_needed" not in matched_categories:
                matched_categories.append("pr_review_needed")
            best_relevance = max(best_relevance, 0.78)
            evidence.append("Reviewers requested on PR")

        if not matched_categories:
            matched_categories = ["general_update"]

        primary_category = matched_categories[0]
        skills = self._extract_skills(text)
        opportunities = self._extract_opportunities(event, matched_categories, skills, evidence)
        actionability = min(
            1.0, 0.35 + (0.45 if opportunities else 0.0) + (0.15 if skills else 0.0)
        )

        next_action = (
            opportunities[0].recommended_action
            if opportunities
            else f"Review the {primary_category.replace('_', ' ')} at the source link."
        )

        body_preview = re.sub(r"\s+", " ", event.body or "").strip()
        summary = [f"{context.organization_name}: {event.title[:180]}"]
        if body_preview:
            summary.append(body_preview[:220] + ("..." if len(body_preview) > 220 else ""))

        entities: list[ExtractedEntity] = [
            ExtractedEntity(entity_type="organization", name=context.organization_name)
        ]
        repo = event.raw_metadata.get("repository")
        if repo:
            entities.append(ExtractedEntity(entity_type="repository", name=str(repo)))
        if event.author:
            entities.append(ExtractedEntity(entity_type="contributor", name=event.author))

        return AIAnalysisResult(
            categories=matched_categories,
            primary_category=primary_category,
            urgency=best_urgency,
            relevance_score=round(best_relevance, 3),
            confidence=0.68 if evidence else 0.45,
            actionability_score=round(actionability, 3),
            summary=summary,
            next_action=next_action,
            required_skills=skills,
            deadline=None,
            entities=entities,
            opportunities=opportunities,
            evidence=evidence or ["Deterministic baseline classification"],
            reasoning_summary=(
                f"Classified as {primary_category} with {best_urgency} urgency "
                f"based on {len(evidence)} deterministic signal(s)."
            ),
        )

    def _extract_skills(self, text: str) -> list[str]:
        found: list[str] = []
        for skill, kws in SKILL_KEYWORDS.items():
            if any(kw in text for kw in kws):
                found.append(skill)
        return found

    def _extract_opportunities(
        self,
        event: NormalizedEvent,
        categories: list[RelevanceCategory],
        skills: list[str],
        evidence: list[str],
    ) -> list[ExtractedOpportunityItem]:
        opp_cats = {
            "newcomer_task",
            "contribution_opportunity",
            "pr_review_needed",
            "mentor_call",
            "gsoc_2027",
            "release_triage",
            "community_meeting",
        }
        matched = [c for c in categories if c in opp_cats]
        if not matched:
            return []

        opp_type = matched[0]
        difficulty = "beginner" if opp_type == "newcomer_task" else "medium"
        action_map = {
            "newcomer_task": "Inspect the issue requirements, reproduce locally, and comment to claim.",
            "contribution_opportunity": "Review contributor guidelines and check open tasks in the thread.",
            "pr_review_needed": "Review the PR diff, run tests locally, and leave constructive feedback.",
            "mentor_call": "Check mentor availability and official communication channels.",
            "gsoc_2027": "Review official GSoC announcement details and align project preparation.",
            "release_triage": "Test the release candidate and report reproduction results.",
            "community_meeting": "Note the meeting schedule and review the public agenda.",
        }
        return [
            ExtractedOpportunityItem(
                title=event.title[:500],
                description=(event.body[:600] or event.title)[:2000],
                opportunity_type=opp_type,
                required_skills=skills,
                difficulty_estimate=difficulty,
                deadline=None,
                evidence=evidence[:3] or [f"Detected {opp_type}"],
                confidence=0.72,
                recommended_action=action_map.get(
                    opp_type, "Inspect source URL and evaluate contribution fit."
                ),
            )
        ]
