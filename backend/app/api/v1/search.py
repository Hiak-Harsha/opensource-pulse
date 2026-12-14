"""Hybrid keyword + token-overlap search across signals and opportunities."""

import re
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings import compute_embedding, cosine_similarity
from app.api.deps import require_consumer_auth
from app.api.v1.opportunities import opp_to_out
from app.api.v1.signals import signal_row_to_out
from app.db.session import get_db
from app.intelligence.hashing import jaccard_title_similarity
from app.models.event import Event
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source

router = APIRouter(prefix="/search", tags=["search"])


@router.get("", dependencies=[Depends(require_consumer_auth)])
async def search_intelligence(
    q: str = Query(min_length=1, max_length=200),
    deduplicate: bool = Query(
        default=True, description="Deduplicate near-identical cross-source titles"
    ),
    semantic: bool = Query(
        default=True, description="Re-rank results using semantic vector similarity"
    ),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Search signals and opportunities using token-aware + semantic hybrid matching."""
    terms = [t for t in re.split(r"\s+", q.strip()) if t]
    conditions = []
    for t in terms:
        pat = f"%{t}%"
        conditions.append(or_(Event.title.ilike(pat), Event.body.ilike(pat)))

    sig_rows = (
        await db.execute(
            select(Signal, Event, Source, Organization)
            .join(Event, Signal.event_id == Event.id)
            .join(Source, Event.source_id == Source.id)
            .join(Organization, Signal.organization_id == Organization.id)
            .where(or_(*conditions))
            .order_by(Signal.composite_score.desc())
            .limit(limit * 2)
        )
    ).all()

    signals_out = []
    seen_items: list[tuple[int, str]] = []
    q_vec = None
    embedding_mode = "keyword"
    if semantic and sig_rows:
        q_vec, embedding_mode = await compute_embedding(q)

    scored_signals: list[tuple[float, Any]] = []
    for s, e, src, o in sig_rows:
        if deduplicate and any(
            prev_src_id != src.id and jaccard_title_similarity(e.title, prev_title) >= 0.8
            for prev_src_id, prev_title in seen_items
        ):
            continue
        seen_items.append((src.id, e.title))
        out = signal_row_to_out(s, e, src, o)
        sim = 0.0
        if q_vec is not None:
            doc_vec, _ = await compute_embedding(f"{e.title} {e.body[:500]}", allow_remote=False)
            sim = cosine_similarity(q_vec, doc_vec)
        scored_signals.append((s.composite_score + max(0.0, sim) * 0.5, out))

    if semantic:
        scored_signals.sort(key=lambda pair: pair[0], reverse=True)
    signals_out = [pair[1] for pair in scored_signals[:limit]]

    opp_conditions = []
    for t in terms:
        pat = f"%{t}%"
        opp_conditions.append(or_(Opportunity.title.ilike(pat), Opportunity.description.ilike(pat)))

    opp_rows = (
        await db.execute(
            select(Opportunity, Organization.name)
            .join(Organization, Opportunity.organization_id == Organization.id)
            .where(or_(*opp_conditions))
            .order_by(Opportunity.composite_score.desc())
            .limit(limit)
        )
    ).all()

    return {
        "query": q,
        "embedding_mode": embedding_mode,
        "signals": signals_out,
        "opportunities": [opp_to_out(o, name) for o, name in opp_rows],
    }
