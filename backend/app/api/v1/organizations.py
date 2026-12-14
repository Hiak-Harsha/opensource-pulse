"""Organization management and organization-scoped intelligence endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    AuthContext,
    assert_owner_access,
    require_admin_auth,
    require_consumer_auth,
)
from app.db.session import get_db
from app.models.event import Event
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source
from app.schemas.api import (
    OpportunityOut,
    OrganizationCreate,
    OrganizationOut,
    OrganizationUpdate,
    SignalOut,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


async def _org_to_out(db: AsyncSession, org: Organization) -> OrganizationOut:
    src_cnt = (
        await db.execute(
            select(func.count(Source.id)).where(
                Source.organization_id == org.id, Source.deleted_at.is_(None)
            )
        )
    ).scalar_one()
    sig_cnt = (
        await db.execute(select(func.count(Signal.id)).where(Signal.organization_id == org.id))
    ).scalar_one()
    opp_cnt = (
        await db.execute(
            select(func.count(Opportunity.id)).where(Opportunity.organization_id == org.id)
        )
    ).scalar_one()
    return OrganizationOut(
        id=org.id,
        name=org.name,
        description=org.description,
        website=org.website,
        enabled=org.enabled,
        tags=org.tags or [],
        created_at=org.created_at,
        updated_at=org.updated_at,
        sources_count=src_cnt,
        signals_count=sig_cnt,
        opportunities_count=opp_cnt,
    )


@router.get("", response_model=list[OrganizationOut], dependencies=[Depends(require_consumer_auth)])
async def list_organizations(db: AsyncSession = Depends(get_db)) -> list[OrganizationOut]:
    orgs = (
        (
            await db.execute(
                select(Organization)
                .where(Organization.deleted_at.is_(None))
                .order_by(Organization.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [await _org_to_out(db, o) for o in orgs]


@router.post(
    "",
    response_model=OrganizationOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_auth)],
)
async def create_organization(
    payload: OrganizationCreate,
    db: AsyncSession = Depends(get_db),
) -> OrganizationOut:
    existing = await db.get(Organization, payload.id)
    if existing and existing.deleted_at is None:
        raise HTTPException(status_code=409, detail=f"Organization {payload.id!r} already exists")
    org = Organization(
        id=payload.id,
        name=payload.name,
        description=payload.description,
        website=payload.website,
        enabled=payload.enabled,
        tags=payload.tags,
    )
    db.add(org)
    await db.commit()
    await db.refresh(org)
    return await _org_to_out(db, org)


@router.get(
    "/{organization_id}",
    response_model=OrganizationOut,
)
async def get_organization(
    organization_id: str,
    auth: AuthContext = Depends(require_consumer_auth),
    db: AsyncSession = Depends(get_db),
) -> OrganizationOut:
    org = await db.get(Organization, organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found")
    assert_owner_access(auth, org.owner_id)
    return await _org_to_out(db, org)


@router.patch(
    "/{organization_id}",
    response_model=OrganizationOut,
)
async def update_organization(
    organization_id: str,
    payload: OrganizationUpdate,
    auth: AuthContext = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db),
) -> OrganizationOut:
    org = await db.get(Organization, organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found")
    assert_owner_access(auth, org.owner_id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(org, field, val)
    await db.commit()
    await db.refresh(org)
    return await _org_to_out(db, org)


@router.get(
    "/{organization_id}/signals",
    response_model=list[SignalOut],
)
async def list_organization_signals(
    organization_id: str,
    limit: int = 50,
    auth: AuthContext = Depends(require_consumer_auth),
    db: AsyncSession = Depends(get_db),
) -> list[SignalOut]:
    org = await db.get(Organization, organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found")
    assert_owner_access(auth, org.owner_id)
    rows = (
        await db.execute(
            select(Signal, Event, Source)
            .join(Event, Signal.event_id == Event.id)
            .join(Source, Event.source_id == Source.id)
            .where(Signal.organization_id == organization_id)
            .order_by(Signal.discovered_at.desc(), Signal.id.desc())
            .limit(min(limit, 200))
        )
    ).all()
    return [
        SignalOut(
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
            categories=sig.categories,
            urgency=sig.urgency,
            relevance_score=sig.relevance_score,
            confidence=sig.confidence,
            actionability_score=sig.actionability_score,
            composite_score=sig.composite_score,
            score_breakdown=sig.score_breakdown,
            summary_bullets=sig.summary_bullets,
            next_action=sig.next_action,
            required_skills=sig.required_skills,
            deadline=sig.deadline,
            evidence=sig.evidence,
            reasoning_summary=sig.reasoning_summary,
            processing_mode=sig.processing_mode,
            ai_provider=sig.ai_provider,
            status=sig.status,
            published_at=sig.published_at,
            discovered_at=sig.discovered_at,
            updated_at=sig.updated_at,
        )
        for sig, ev, src in rows
    ]


@router.get(
    "/{organization_id}/opportunities",
    response_model=list[OpportunityOut],
)
async def list_organization_opportunities(
    organization_id: str,
    limit: int = 50,
    auth: AuthContext = Depends(require_consumer_auth),
    db: AsyncSession = Depends(get_db),
) -> list[OpportunityOut]:
    org = await db.get(Organization, organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found")
    assert_owner_access(auth, org.owner_id)
    opps = (
        (
            await db.execute(
                select(Opportunity)
                .where(Opportunity.organization_id == organization_id)
                .order_by(Opportunity.composite_score.desc(), Opportunity.id.desc())
                .limit(min(limit, 200))
            )
        )
        .scalars()
        .all()
    )
    return [
        OpportunityOut(
            id=o.id,
            organization_id=o.organization_id,
            organization_name=org.name,
            repository_id=o.repository_id,
            signal_id=o.signal_id,
            title=o.title,
            description=o.description,
            opportunity_type=o.opportunity_type,
            source_url=o.source_url,
            related_ref=o.related_ref,
            required_skills=o.required_skills,
            difficulty_estimate=o.difficulty_estimate,
            deadline=o.deadline,
            evidence=o.evidence,
            confidence=o.confidence,
            composite_score=o.composite_score,
            score_breakdown=o.score_breakdown,
            recommended_action=o.recommended_action,
            status=o.status,
            first_discovered_at=o.first_discovered_at,
            last_confirmed_at=o.last_confirmed_at,
            last_changed_at=o.last_changed_at,
        )
        for o in opps
    ]


@router.get("/{organization_id}/health")
async def get_organization_health(
    organization_id: str,
    auth: AuthContext = Depends(require_consumer_auth),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return ecosystem health and maintainer responsiveness metrics for an organization."""
    org = await db.get(Organization, organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found")
    assert_owner_access(auth, org.owner_id)

    active_sources = (
        await db.execute(
            select(func.count(Source.id)).where(
                Source.organization_id == organization_id,
                Source.enabled.is_(True),
                Source.deleted_at.is_(None),
            )
        )
    ).scalar_one()
    total_signals = (
        await db.execute(
            select(func.count(Signal.id)).where(Signal.organization_id == organization_id)
        )
    ).scalar_one()
    decisions = (
        await db.execute(
            select(func.count(Signal.id)).where(
                Signal.organization_id == organization_id,
                Signal.primary_category == "maintainer_decision",
            )
        )
    ).scalar_one()
    open_opps = (
        await db.execute(
            select(func.count(Opportunity.id)).where(
                Opportunity.organization_id == organization_id,
                Opportunity.status.in_(
                    ["discovered", "verified", "active", "updated", "closing_soon"]
                ),
            )
        )
    ).scalar_one()
    closed_opps = (
        await db.execute(
            select(func.count(Opportunity.id)).where(
                Opportunity.organization_id == organization_id,
                Opportunity.status == "closed",
            )
        )
    ).scalar_one()

    responsiveness = min(1.0, round(0.35 + (decisions * 0.08) + (closed_opps * 0.1), 3))
    return {
        "organization_id": org.id,
        "organization_name": org.name,
        "active_sources": active_sources,
        "total_signals": total_signals,
        "maintainer_decisions": decisions,
        "open_opportunities": open_opps,
        "closed_opportunities": closed_opps,
        "responsiveness_score": responsiveness,
    }
