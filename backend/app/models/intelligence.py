"""Signal, Opportunity, AIAssessment, Entity, and EntityRelationship ORM models."""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now


class AIAssessment(Base):
    __tablename__ = "ai_assessments"
    __table_args__ = (
        Index("ix_ai_assessments_cache", "content_hash", "model_name", "prompt_version"),
        Index("ix_ai_assessments_event_id", "event_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    processing_mode: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # ai | deterministic | pending_ai
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    structured_output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)

    event: Mapped["Event"] = relationship(back_populates="ai_assessments")


class Signal(Base):
    __tablename__ = "signals"
    __table_args__ = (
        UniqueConstraint("event_id", name="uq_signals_event_id"),
        Index("ix_signals_org_urgency", "organization_id", "urgency"),
        Index("ix_signals_category_published", "primary_category", "published_at"),
        Index("ix_signals_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[str] = mapped_column(
        String(100), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    primary_category: Mapped[str] = mapped_column(String(64), nullable=False)
    categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    urgency: Mapped[str] = mapped_column(String(32), nullable=False)
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    actionability_score: Mapped[float] = mapped_column(Float, nullable=False)
    composite_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    score_breakdown: Mapped[dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    summary_bullets: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    next_action: Mapped[str] = mapped_column(Text, nullable=False)
    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(nullable=True)
    evidence: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    reasoning_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_mode: Mapped[str] = mapped_column(
        String(32), default="deterministic", nullable=False
    )
    ai_provider: Mapped[str] = mapped_column(String(64), default="deterministic", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(default=utc_now, onupdate=utc_now, nullable=False)

    event: Mapped["Event"] = relationship(back_populates="signals")
    organization: Mapped["Organization"] = relationship(back_populates="signals")


class Opportunity(Base):
    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("source_url", "opportunity_type", name="uq_opportunities_url_type"),
        Index("ix_opportunities_org_status", "organization_id", "status"),
        Index("ix_opportunities_score", "composite_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    organization_id: Mapped[str] = mapped_column(
        String(100), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    repository_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("repositories.id", ondelete="SET NULL"), nullable=True
    )
    signal_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("signals.id", ondelete="SET NULL"), nullable=True
    )
    event_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(1000), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    opportunity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    related_ref: Mapped[str | None] = mapped_column(String(500), nullable=True)
    required_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    difficulty_estimate: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    deadline: Mapped[datetime | None] = mapped_column(nullable=True)
    evidence: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    composite_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    score_breakdown: Mapped[dict[str, float]] = mapped_column(JSON, default=dict, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default="discovered", nullable=False
    )  # discovered|verified|active|updated|closing_soon|closed|expired|uncertain
    first_discovered_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)
    last_confirmed_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)
    last_changed_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)

    organization: Mapped["Organization"] = relationship(back_populates="opportunities")


class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (
        UniqueConstraint("entity_type", "canonical_name", name="uq_entities_type_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(64), nullable=False)
    canonical_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    external_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)


class EntityRelationship(Base):
    __tablename__ = "entity_relationships"
    __table_args__ = (
        Index("ix_entity_rel_from", "from_entity_id", "relationship_type"),
        Index("ix_entity_rel_to", "to_entity_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    from_entity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    )
    to_entity_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("entities.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    event_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(default=utc_now, nullable=False)
