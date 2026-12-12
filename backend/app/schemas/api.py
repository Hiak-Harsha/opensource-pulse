"""Pydantic v2 request and response schemas for the OpenSource Pulse REST API."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    version: str
    environment: str
    database: str
    scheduler: str
    ai_provider: str
    ai_available: bool
    connectors_registered: list[str]
    last_successful_sync_at: datetime | None = None


class OrganizationCreate(BaseModel):
    id: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    website: str | None = None
    enabled: bool = True
    tags: list[str] = Field(default_factory=list)


class OrganizationUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    website: str | None = None
    enabled: bool | None = None
    tags: list[str] | None = None


class OrganizationOut(BaseModel):
    id: str
    name: str
    description: str | None
    website: str | None
    enabled: bool
    tags: list[str]
    created_at: datetime
    updated_at: datetime
    sources_count: int = 0
    signals_count: int = 0
    opportunities_count: int = 0


class SourceCreate(BaseModel):
    organization_id: str
    name: str = Field(min_length=1, max_length=255)
    source_type: str
    config_json: dict[str, Any] = Field(default_factory=dict)
    polling_interval: int = Field(default=300, ge=30, le=86400)
    reliability_weight: float = Field(default=0.85, ge=0.0, le=1.0)
    enabled: bool = True


class SourceUpdate(BaseModel):
    name: str | None = None
    config_json: dict[str, Any] | None = None
    polling_interval: int | None = Field(default=None, ge=30, le=86400)
    reliability_weight: float | None = Field(default=None, ge=0.0, le=1.0)
    enabled: bool | None = None


class SourceSyncStateOut(BaseModel):
    last_successful_sync_at: datetime | None = None
    last_attempted_sync_at: datetime | None = None
    next_scheduled_sync_at: datetime | None = None
    last_http_status: int | None = None
    consecutive_failures: int = 0
    circuit_open_until: datetime | None = None
    error_details: str | None = None
    items_discovered: int = 0
    items_changed: int = 0
    items_ignored: int = 0
    last_duration_ms: float | None = None


class SourceOut(BaseModel):
    id: int
    organization_id: str
    name: str
    source_type: str
    config_json: dict[str, Any]
    polling_interval: int
    reliability_weight: float
    enabled: bool
    created_at: datetime
    updated_at: datetime
    sync_state: SourceSyncStateOut | None = None


class SyncTriggerRequest(BaseModel):
    organization_id: str | None = None
    source_id: int | None = None
    async_mode: bool = False


class SyncRunOut(BaseModel):
    id: str
    trigger_type: str
    scope_type: str
    scope_id: str | None
    status: str
    sources_total: int
    sources_succeeded: int
    sources_failed: int
    items_discovered: int
    items_changed: int
    items_ignored: int
    error_summary: list[dict[str, Any]]
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None


class SignalOut(BaseModel):
    id: int
    event_id: int
    external_item_id: str
    organization_id: str
    organization_name: str | None = None
    source_id: int
    source_type: str
    title: str
    source_url: str
    primary_category: str
    categories: list[str]
    urgency: str
    relevance_score: float
    confidence: float
    actionability_score: float
    composite_score: float
    score_breakdown: dict[str, float]
    summary_bullets: list[str]
    next_action: str
    required_skills: list[str]
    deadline: datetime | None
    evidence: list[str]
    reasoning_summary: str | None
    processing_mode: str
    ai_provider: str
    status: str
    published_at: datetime | None
    discovered_at: datetime
    updated_at: datetime


class PaginatedSignalsResponse(BaseModel):
    items: list[SignalOut]
    next_cursor: str | None = None
    total_matching: int


class OpportunityOut(BaseModel):
    id: int
    organization_id: str
    organization_name: str | None = None
    repository_id: int | None
    signal_id: int | None
    title: str
    description: str
    opportunity_type: str
    source_url: str
    related_ref: str | None
    required_skills: list[str]
    difficulty_estimate: str
    deadline: datetime | None
    evidence: list[str]
    confidence: float
    composite_score: float
    score_breakdown: dict[str, float]
    recommended_action: str
    status: str
    first_discovered_at: datetime
    last_confirmed_at: datetime
    last_changed_at: datetime


class DigestResponse(BaseModel):
    period: str
    generated_at: datetime
    total_signals: int
    high_priority_count: int
    gsoc_announcements: list[SignalOut]
    top_opportunities: list[OpportunityOut]
    important_developments: list[SignalOut]
    upcoming_deadlines: list[OpportunityOut]
    organization_activity: dict[str, int]


class FeedbackCreate(BaseModel):
    signal_id: int | None = None
    opportunity_id: int | None = None
    feedback_type: str = Field(
        pattern=r"^(incorrect_classification|irrelevant_signal|incorrect_urgency|invalid_opportunity|incorrect_summary)$"
    )
    expected_value: str | None = None
    comment: str | None = None


class FeedbackOut(BaseModel):
    id: int
    signal_id: int | None
    opportunity_id: int | None
    feedback_type: str
    expected_value: str | None
    comment: str | None
    created_at: datetime


class WebhookCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    target_url: str
    event_types: list[str] = Field(default_factory=list)
    enabled: bool = True


class WebhookOut(BaseModel):
    id: int
    name: str
    target_url: str
    event_types: list[str]
    enabled: bool
    created_at: datetime


class DashboardStatsOut(BaseModel):
    organizations_monitored: int
    active_sources: int
    failing_sources: int
    signals_discovered: int
    high_priority_signals: int
    open_opportunities: int
    latest_sync: SyncRunOut | None = None
