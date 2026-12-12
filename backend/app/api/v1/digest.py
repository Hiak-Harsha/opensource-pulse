"""Daily and weekly intelligence digest endpoints."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_consumer_auth
from app.api.v1.opportunities import opp_to_out
from app.api.v1.signals import signal_row_to_out
from app.db.session import get_db
from app.models.event import Event
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source
from app.schemas.api import DigestResponse

router = APIRouter(prefix="/digest", tags=["digest"])


async def _build_digest(db: AsyncSession, *, days: int, period_label: str) -> DigestResponse:
    now = datetime.now(UTC)
    cutoff = now - timedelta(days=days)

    rows = (
        await db.execute(
            select(Signal, Event, Source, Organization)
            .join(Event, Signal.event_id == Event.id)
            .join(Source, Event.source_id == Source.id)
            .join(Organization, Signal.organization_id == Organization.id)
            .where(Signal.discovered_at >= cutoff)
            .order_by(Signal.composite_score.desc(), Signal.id.desc())
            .limit(100)
        )
    ).all()

    seen_urls: set[str] = set()
    all_signals = []
    org_activity: dict[str, int] = {}
    for sig, ev, src, org in rows:
        if ev.source_url in seen_urls:
            continue
        seen_urls.add(ev.source_url)
        out = signal_row_to_out(sig, ev, src, org)
        all_signals.append(out)
        org_activity[org.name] = org_activity.get(org.name, 0) + 1

    gsoc = [
        s
        for s in all_signals
        if s.primary_category in ("gsoc_2027", "policy_update", "mentor_call")
    ][:10]
    important = [s for s in all_signals if s.urgency in ("critical", "high")][:15]

    opp_rows = (
        await db.execute(
            select(Opportunity, Organization.name)
            .join(Organization, Opportunity.organization_id == Organization.id)
            .where(
                Opportunity.status.in_(
                    ["discovered", "verified", "active", "updated", "closing_soon"]
                )
            )
            .order_by(Opportunity.composite_score.desc())
            .limit(20)
        )
    ).all()
    top_opps = [opp_to_out(o, name) for o, name in opp_rows[:10]]
    deadlines = [opp_to_out(o, name) for o, name in opp_rows if o.deadline and o.deadline >= now]

    return DigestResponse(
        period=period_label,
        generated_at=now,
        total_signals=len(all_signals),
        high_priority_count=len([s for s in all_signals if s.urgency in ("critical", "high")]),
        gsoc_announcements=gsoc,
        top_opportunities=top_opps,
        important_developments=important,
        upcoming_deadlines=deadlines,
        organization_activity=org_activity,
    )


@router.get("", response_model=DigestResponse, dependencies=[Depends(require_consumer_auth)])
async def get_default_digest(db: AsyncSession = Depends(get_db)) -> DigestResponse:
    return await _build_digest(db, days=1, period_label="daily")


@router.get("/daily", response_model=DigestResponse, dependencies=[Depends(require_consumer_auth)])
async def get_daily_digest(db: AsyncSession = Depends(get_db)) -> DigestResponse:
    return await _build_digest(db, days=1, period_label="daily")


@router.get("/weekly", response_model=DigestResponse, dependencies=[Depends(require_consumer_auth)])
async def get_weekly_digest(db: AsyncSession = Depends(get_db)) -> DigestResponse:
    return await _build_digest(db, days=7, period_label="weekly")
