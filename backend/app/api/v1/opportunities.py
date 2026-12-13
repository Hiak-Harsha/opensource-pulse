"""Opportunity explorer endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, assert_owner_access, require_consumer_auth
from app.db.session import get_db
from app.intelligence.ranking import compute_skill_match_score
from app.models.intelligence import Opportunity
from app.models.organization import Organization
from app.schemas.api import OpportunityOut

router = APIRouter(prefix="/opportunities", tags=["opportunities"])


def opp_to_out(o: Opportunity, org_name: str | None) -> OpportunityOut:
    return OpportunityOut(
        id=o.id,
        organization_id=o.organization_id,
        organization_name=org_name,
        repository_id=o.repository_id,
        signal_id=o.signal_id,
        title=o.title,
        description=o.description,
        opportunity_type=o.opportunity_type,
        source_url=o.source_url,
        related_ref=o.related_ref,
        required_skills=o.required_skills or [],
        difficulty_estimate=o.difficulty_estimate,
        deadline=o.deadline,
        evidence=o.evidence or [],
        confidence=o.confidence,
        composite_score=o.composite_score,
        score_breakdown=o.score_breakdown or {},
        recommended_action=o.recommended_action,
        status=o.status,
        first_discovered_at=o.first_discovered_at,
        last_confirmed_at=o.last_confirmed_at,
        last_changed_at=o.last_changed_at,
    )


@router.get("", response_model=list[OpportunityOut], dependencies=[Depends(require_consumer_auth)])
async def list_opportunities(
    org: str | None = None,
    status: str | None = None,
    opportunity_type: str | None = None,
    difficulty: str | None = None,
    skill: str | None = None,
    skills: str | None = Query(
        default=None,
        description="Comma-separated developer skills for personalized skill_match ranking",
    ),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
) -> list[OpportunityOut]:
    stmt = (
        select(Opportunity, Organization.name)
        .join(Organization, Opportunity.organization_id == Organization.id)
        .order_by(Opportunity.composite_score.desc(), Opportunity.id.desc())
        .limit(limit)
    )
    if org:
        stmt = stmt.where(Opportunity.organization_id == org)
    if status:
        stmt = stmt.where(Opportunity.status == status)
    if opportunity_type:
        stmt = stmt.where(Opportunity.opportunity_type == opportunity_type)
    if difficulty:
        stmt = stmt.where(Opportunity.difficulty_estimate == difficulty)

    user_skills = [s.strip() for s in (skills or "").split(",") if s.strip()]
    rows = (await db.execute(stmt)).all()
    results: list[OpportunityOut] = []
    for o, org_name in rows:
        if skill and not any(skill.lower() in s.lower() for s in (o.required_skills or [])):
            continue
        out = opp_to_out(o, org_name)
        if user_skills:
            sm = compute_skill_match_score(out.required_skills, user_skills)
            out.score_breakdown = {**out.score_breakdown, "skill_match": sm}
            out.composite_score = round(out.composite_score * 0.85 + sm * 0.15, 4)
        results.append(out)
    if user_skills:
        results.sort(key=lambda x: x.composite_score, reverse=True)
    return results


@router.get(
    "/{opportunity_id}",
    response_model=OpportunityOut,
)
async def get_opportunity(
    opportunity_id: int,
    auth: AuthContext = Depends(require_consumer_auth),
    db: AsyncSession = Depends(get_db),
) -> OpportunityOut:
    row = (
        await db.execute(
            select(Opportunity, Organization.name, Organization.owner_id)
            .join(Organization, Opportunity.organization_id == Organization.id)
            .where(Opportunity.id == opportunity_id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Opportunity not found")
    o, org_name, owner_id = row
    assert_owner_access(auth, owner_id)
    return opp_to_out(o, org_name)
