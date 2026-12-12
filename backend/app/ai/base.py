"""Provider-independent AI abstraction and validated output schemas."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.connectors.base import NormalizedEvent

RelevanceCategory = Literal[
    "gsoc_2027",
    "mentor_call",
    "community_meeting",
    "release_triage",
    "policy_update",
    "maintainer_decision",
    "pr_review_needed",
    "contribution_opportunity",
    "newcomer_task",
    "project_announcement",
    "technical_discussion",
    "security_advisory",
    "community_event",
    "general_update",
    "low_signal",
]

UrgencyLevel = Literal["critical", "high", "medium", "low"]


class ExtractedEntity(BaseModel):
    entity_type: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)


class ExtractedOpportunityItem(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    description: str = Field(min_length=1, max_length=2000)
    opportunity_type: str = Field(min_length=1, max_length=64)
    required_skills: list[str] = Field(default_factory=list)
    difficulty_estimate: Literal["beginner", "medium", "advanced"] = "medium"
    deadline: datetime | None = None
    evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)
    recommended_action: str = Field(min_length=1, max_length=1000)


class AIAnalysisResult(BaseModel):
    """Strict schema every AI or deterministic assessment must conform to."""

    categories: list[RelevanceCategory] = Field(min_length=1)
    primary_category: RelevanceCategory
    urgency: UrgencyLevel
    relevance_score: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    actionability_score: float = Field(ge=0.0, le=1.0)
    summary: list[str] = Field(min_length=1, max_length=5)
    next_action: str = Field(min_length=1, max_length=1000)
    required_skills: list[str] = Field(default_factory=list)
    deadline: datetime | None = None
    entities: list[ExtractedEntity] = Field(default_factory=list)
    opportunities: list[ExtractedOpportunityItem] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)
    reasoning_summary: str = Field(min_length=1, max_length=1000)


class AIContext(BaseModel):
    organization_id: str
    organization_name: str
    organization_tags: list[str] = Field(default_factory=list)
    source_type: str
    source_reliability: float = 0.85


class BaseAIProvider(ABC):
    """Abstract interface for AI intelligence providers."""

    provider_name: str = "base"
    model_name: str = "unknown"

    @abstractmethod
    async def is_available(self) -> bool:
        """Check whether the provider is currently reachable."""

    @abstractmethod
    async def analyze_event(
        self,
        event: NormalizedEvent,
        context: AIContext,
    ) -> AIAnalysisResult:
        """Perform full structured intelligence extraction for an event."""

    async def classify(self, event: NormalizedEvent, context: AIContext) -> dict:
        res = await self.analyze_event(event, context)
        return {
            "categories": res.categories,
            "primary_category": res.primary_category,
            "urgency": res.urgency,
            "relevance_score": res.relevance_score,
        }

    async def summarize(self, event: NormalizedEvent, context: AIContext) -> list[str]:
        return (await self.analyze_event(event, context)).summary

    async def extract_entities(
        self, event: NormalizedEvent, context: AIContext
    ) -> list[ExtractedEntity]:
        return (await self.analyze_event(event, context)).entities

    async def extract_opportunities(
        self, event: NormalizedEvent, context: AIContext
    ) -> list[ExtractedOpportunityItem]:
        return (await self.analyze_event(event, context)).opportunities

    async def assess_actionability(self, event: NormalizedEvent, context: AIContext) -> dict:
        res = await self.analyze_event(event, context)
        return {
            "actionability_score": res.actionability_score,
            "next_action": res.next_action,
            "required_skills": res.required_skills,
        }
