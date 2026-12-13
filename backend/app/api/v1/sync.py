"""Synchronization trigger and run history endpoints."""

import asyncio
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, assert_owner_access, require_admin_auth, require_consumer_auth
from app.db.session import get_db, get_session_factory
from app.ingestion.engine import IngestionService
from app.models.sync import SyncRun
from app.schemas.api import SyncRunOut, SyncTriggerRequest

router = APIRouter(prefix="/sync", tags=["sync"])


def _run_to_out(r: SyncRun) -> SyncRunOut:
    return SyncRunOut(
        id=r.id,
        trigger_type=r.trigger_type,
        scope_type=r.scope_type,
        scope_id=r.scope_id,
        status=r.status,
        sources_total=r.sources_total,
        sources_succeeded=r.sources_succeeded,
        sources_failed=r.sources_failed,
        items_discovered=r.items_discovered,
        items_changed=r.items_changed,
        items_ignored=r.items_ignored,
        error_summary=r.error_summary or [],
        started_at=r.started_at,
        finished_at=r.finished_at,
        duration_ms=r.duration_ms,
    )


async def _background_sync(organization_id: str | None, source_id: int | None) -> None:
    factory = get_session_factory()
    async with factory() as session:
        service = IngestionService()
        await service.run_sync(
            session,
            trigger_type="manual_async",
            organization_id=organization_id,
            source_id=source_id,
        )


@router.post("", response_model=SyncRunOut, dependencies=[Depends(require_admin_auth)])
async def trigger_sync(
    payload: SyncTriggerRequest | None = None,
    db: AsyncSession = Depends(get_db),
) -> SyncRunOut:
    """Trigger synchronization across all active sources, an organization, or a single source."""
    req = payload or SyncTriggerRequest()
    if req.async_mode:
        asyncio.create_task(_background_sync(req.organization_id, req.source_id))
        return SyncRunOut(
            id=str(uuid.uuid4()),
            trigger_type="manual_async",
            scope_type="source"
            if req.source_id
            else ("organization" if req.organization_id else "all"),
            scope_id=str(req.source_id or req.organization_id or "") or None,
            status="running",
            sources_total=0,
            sources_succeeded=0,
            sources_failed=0,
            items_discovered=0,
            items_changed=0,
            items_ignored=0,
            error_summary=[],
            started_at=datetime.now(UTC),
            finished_at=None,
            duration_ms=None,
        )

    service = IngestionService()
    run = await service.run_sync(
        db,
        trigger_type="manual",
        organization_id=req.organization_id,
        source_id=req.source_id,
    )
    return _run_to_out(run)


@router.get("/runs", response_model=list[SyncRunOut], dependencies=[Depends(require_consumer_auth)])
async def list_sync_runs(
    limit: int = 30,
    db: AsyncSession = Depends(get_db),
) -> list[SyncRunOut]:
    runs = (
        (
            await db.execute(
                select(SyncRun).order_by(SyncRun.started_at.desc()).limit(min(limit, 100))
            )
        )
        .scalars()
        .all()
    )
    return [_run_to_out(r) for r in runs]


@router.get(
    "/runs/{run_id}",
    response_model=SyncRunOut,
)
async def get_sync_run(
    run_id: str,
    auth: AuthContext = Depends(require_consumer_auth),
    db: AsyncSession = Depends(get_db),
) -> SyncRunOut:
    run = await db.get(SyncRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Sync run not found")
    assert_owner_access(auth, run.owner_id)
    return _run_to_out(run)
