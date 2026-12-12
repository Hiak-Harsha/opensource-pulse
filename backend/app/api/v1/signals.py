"""Signals explorer API with cursor pagination and multi-dimensional filtering."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_consumer_auth
from app.db.session import get_db
from app.models.event import Event
from app.models.intelligence import Signal
from app.models.organization import Organization, Source
from app.schemas.api import PaginatedSignalsResponse, SignalOut

router = APIRouter(prefix="/signals", tags=["signals"])

URGENCY_ORDER = ["low", "medium", "high", "critical"]


def signal_row_to_out(sig: Signal, ev: Event, src: Source, org: Organization) -> SignalOut:
    return SignalOut(
        id=sig.id,
        event_id=sig.event_id,
        external_item_id=ev.external_item_id,
        organization_id=sig.organization_id,
        organization_name=org.name,
        source_id=ev.source_id,
        source_type=src.source_type,
        title=ev.title,
        source_url=ev.source_url,
        primary_category=sig.primary_category,
        categories=sig.categories or [],
        urgency=sig.urgency,
        relevance_score=sig.relevance_score,
        confidence=sig.confidence,
        actionability_score=sig.actionability_score,
        composite_score=sig.composite_score,
        score_breakdown=sig.score_breakdown or {},
        summary_bullets=sig.summary_bullets or [],
        next_action=sig.next_action,
        required_skills=sig.required_skills or [],
        deadline=sig.deadline,
        evidence=sig.evidence or [],
        reasoning_summary=sig.reasoning_summary,
        processing_mode=sig.processing_mode,
        ai_provider=sig.ai_provider,
        status=sig.status,
        published_at=sig.published_at,
        discovered_at=sig.discovered_at,
        updated_at=sig.updated_at,
    )


@router.get(
    "",
    response_model=PaginatedSignalsResponse,
    dependencies=[Depends(require_consumer_auth)],
)
async def list_signals(
    org: str | None = None,
    category: str | None = None,
    urgency: str | None = None,
    min_urgency: str | None = None,
    from_dt: datetime | None = Query(default=None, alias="from"),
    to_dt: datetime | None = Query(default=None, alias="to"),
    source_type: str | None = None,
    search: str | None = None,
    status: str | None = None,
    updated_after: datetime | None = None,
    cursor: int | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> PaginatedSignalsResponse:
    """List prioritized signals with stable cursor pagination and filtering."""
    base = (
        select(Signal, Event, Source, Organization)
        .join(Event, Signal.event_id == Event.id)
        .join(Source, Event.source_id == Source.id)
        .join(Organization, Signal.organization_id == Organization.id)
    )
    filters = []
    if org:
        filters.append(Signal.organization_id == org)
    if category:
        filters.append(Signal.primary_category == category)
    if urgency:
        filters.append(Signal.urgency == urgency)
    if min_urgency and min_urgency in URGENCY_ORDER:
        idx = URGENCY_ORDER.index(min_urgency)
        filters.append(Signal.urgency.in_(URGENCY_ORDER[idx:]))
    if from_dt:
        filters.append(Signal.published_at >= from_dt)
    if to_dt:
        filters.append(Signal.published_at <= to_dt)
    if source_type:
        filters.append(Source.source_type == source_type)
    if status:
        filters.append(Signal.status == status)
    if updated_after:
        filters.append(Signal.updated_at >= updated_after)
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Event.title.ilike(pattern), Event.body.ilike(pattern)))

    if filters:
        base = base.where(*filters)

    count_stmt = (
        select(func.count(Signal.id))
        .select_from(Signal)
        .join(Event, Signal.event_id == Event.id)
        .join(Source, Event.source_id == Source.id)
    )
    if filters:
        count_stmt = count_stmt.where(*filters)
    total_matching = (await db.execute(count_stmt)).scalar_one()

    if cursor is not None:
        base = base.where(Signal.id < cursor)

    rows = (await db.execute(base.order_by(Signal.id.desc()).limit(limit + 1))).all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    next_cursor = str(page_rows[-1][0].id) if has_more and page_rows else None

    return PaginatedSignalsResponse(
        items=[signal_row_to_out(s, e, src, o) for s, e, src, o in page_rows],
        next_cursor=next_cursor,
        total_matching=total_matching,
    )
