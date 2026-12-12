"""Health and dashboard overview endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.engine import get_primary_ai_provider
from app.api.deps import require_consumer_auth
from app.connectors import registry as connector_registry
from app.core.config import get_settings
from app.db.session import get_db
from app.models.intelligence import Opportunity, Signal
from app.models.organization import Organization, Source
from app.models.sync import SourceSyncState, SyncRun
from app.schemas.api import DashboardStatsOut, HealthResponse, SyncRunOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def get_health(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """Return service, database, scheduler, connector, and AI provider health."""
    settings = get_settings()
    db_status = "healthy"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "unavailable"

    ai_provider = get_primary_ai_provider()
    ai_ok = await ai_provider.is_available()

    last_sync = (
        await db.execute(
            select(SyncRun)
            .where(SyncRun.status.in_(["completed", "partial_failure"]))
            .order_by(SyncRun.finished_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    from app.scheduling.scheduler import scheduler_status

    return HealthResponse(
        status="ok" if db_status == "healthy" else "degraded",
        version=settings.app_version,
        environment=settings.environment,
        database=db_status,
        scheduler=scheduler_status(),
        ai_provider=f"{ai_provider.provider_name}:{ai_provider.model_name}",
        ai_available=ai_ok,
        connectors_registered=connector_registry.supported_types(),
        last_successful_sync_at=last_sync.finished_at if last_sync else None,
    )


@router.get(
    "/dashboard/stats",
    response_model=DashboardStatsOut,
    dependencies=[Depends(require_consumer_auth)],
)
async def get_dashboard_stats(db: AsyncSession = Depends(get_db)) -> DashboardStatsOut:
    """Return aggregated metrics for the main dashboard."""
    orgs_count = (
        await db.execute(
            select(func.count(Organization.id)).where(
                Organization.enabled.is_(True), Organization.deleted_at.is_(None)
            )
        )
    ).scalar_one()
    active_sources = (
        await db.execute(
            select(func.count(Source.id)).where(
                Source.enabled.is_(True), Source.deleted_at.is_(None)
            )
        )
    ).scalar_one()
    failing_sources = (
        await db.execute(
            select(func.count(SourceSyncState.source_id)).where(
                SourceSyncState.consecutive_failures > 0
            )
        )
    ).scalar_one()
    signals_count = (await db.execute(select(func.count(Signal.id)))).scalar_one()
    high_prio = (
        await db.execute(
            select(func.count(Signal.id)).where(Signal.urgency.in_(["critical", "high"]))
        )
    ).scalar_one()
    open_opps = (
        await db.execute(
            select(func.count(Opportunity.id)).where(
                Opportunity.status.in_(
                    ["discovered", "verified", "active", "updated", "closing_soon"]
                )
            )
        )
    ).scalar_one()
    latest = (
        await db.execute(select(SyncRun).order_by(SyncRun.started_at.desc()).limit(1))
    ).scalar_one_or_none()

    return DashboardStatsOut(
        organizations_monitored=orgs_count,
        active_sources=active_sources,
        failing_sources=failing_sources,
        signals_discovered=signals_count,
        high_priority_signals=high_prio,
        open_opportunities=open_opps,
        latest_sync=SyncRunOut(
            id=latest.id,
            trigger_type=latest.trigger_type,
            scope_type=latest.scope_type,
            scope_id=latest.scope_id,
            status=latest.status,
            sources_total=latest.sources_total,
            sources_succeeded=latest.sources_succeeded,
            sources_failed=latest.sources_failed,
            items_discovered=latest.items_discovered,
            items_changed=latest.items_changed,
            items_ignored=latest.items_ignored,
            error_summary=latest.error_summary,
            started_at=latest.started_at,
            finished_at=latest.finished_at,
            duration_ms=latest.duration_ms,
        )
        if latest
        else None,
    )
