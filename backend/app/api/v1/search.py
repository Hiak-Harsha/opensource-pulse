"""Keyword search endpoint across signals and opportunities."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_consumer_auth
from app.api.v1.opportunities import opp_to_out
from app.api.v1.signals import signal_row_to_out
from app.db.session import get_db
from app.models.event import Event
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", dependencies=[Depends(require_consumer_auth)])
async def search_intelligence(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Search signals and opportunities by keyword."""
    pattern = f"%{q.strip()}%"
    sig_rows = (
        await db.execute(
            select(Signal, Event, Source, Organization)
            .join(Event, Signal.event_id == Event.id)
            .join(Source, Event.source_id == Source.id)
            .join(Organization, Signal.organization_id == Organization.id)
            .where(or_(Event.title.ilike(pattern), Event.body.ilike(pattern)))
            .order_by(Signal.composite_score.desc())
            .limit(limit)
        )
    ).all()

    opp_rows = (
        await db.execute(
            select(Opportunity, Organization.name)
            .join(Organization, Opportunity.organization_id == Organization.id)
            .where(or_(Opportunity.title.ilike(pattern), Opportunity.description.ilike(pattern)))
            .order_by(Opportunity.composite_score.desc())
            .limit(limit)
        )
    ).all()

    return {
        "query": q,
        "signals": [signal_row_to_out(s, e, src, o) for s, e, src, o in sig_rows],
        "opportunities": [opp_to_out(o, name) for o, name in opp_rows],
    }
