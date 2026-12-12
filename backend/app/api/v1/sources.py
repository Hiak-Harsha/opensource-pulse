"""Source management and connector metadata endpoints."""

from datetime import UTC, datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin_auth, require_consumer_auth
from app.connectors import registry as connector_registry
from app.connectors.base import ConnectorHealth, ConnectorMetadata, SourceContext
from app.db.session import get_db
from app.models.organization import Organization, Source
from app.models.sync import SourceSyncState
from app.schemas.api import SourceCreate, SourceOut, SourceSyncStateOut, SourceUpdate

router = APIRouter(prefix="/sources", tags=["sources"])


def _source_to_out(src: Source, state: SourceSyncState | None) -> SourceOut:
    return SourceOut(
        id=src.id,
        organization_id=src.organization_id,
        name=src.name,
        source_type=src.source_type,
        config_json=src.config_json or {},
        polling_interval=src.polling_interval,
        reliability_weight=src.reliability_weight,
        enabled=src.enabled,
        created_at=src.created_at,
        updated_at=src.updated_at,
        sync_state=SourceSyncStateOut(
            last_successful_sync_at=state.last_successful_sync_at,
            last_attempted_sync_at=state.last_attempted_sync_at,
            next_scheduled_sync_at=state.next_scheduled_sync_at,
            last_http_status=state.last_http_status,
            consecutive_failures=state.consecutive_failures,
            circuit_open_until=state.circuit_open_until,
            error_details=state.error_details,
            items_discovered=state.items_discovered,
            items_changed=state.items_changed,
            items_ignored=state.items_ignored,
            last_duration_ms=state.last_duration_ms,
        )
        if state
        else None,
    )


@router.get(
    "/connectors",
    response_model=list[ConnectorMetadata],
    dependencies=[Depends(require_consumer_auth)],
)
async def list_supported_connectors() -> list[ConnectorMetadata]:
    """List all registered connectors and their configuration schemas."""
    return connector_registry.list_metadata()


@router.get("", response_model=list[SourceOut], dependencies=[Depends(require_consumer_auth)])
async def list_sources(
    organization_id: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[SourceOut]:
    stmt = (
        select(Source, SourceSyncState)
        .outerjoin(SourceSyncState, Source.id == SourceSyncState.source_id)
        .where(Source.deleted_at.is_(None))
        .order_by(Source.id.asc())
    )
    if organization_id:
        stmt = stmt.where(Source.organization_id == organization_id)
    rows = (await db.execute(stmt)).all()
    return [_source_to_out(src, state) for src, state in rows]


@router.post(
    "",
    response_model=SourceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_auth)],
)
async def create_source(
    payload: SourceCreate,
    db: AsyncSession = Depends(get_db),
) -> SourceOut:
    org = await db.get(Organization, payload.organization_id)
    if org is None or org.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Organization not found")

    try:
        connector = connector_registry.get(payload.source_type)
        connector.validate_config(payload.config_json)
    except KeyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Invalid source config: {exc}") from exc

    src = Source(
        organization_id=payload.organization_id,
        name=payload.name,
        source_type=payload.source_type,
        config_json=payload.config_json,
        polling_interval=payload.polling_interval,
        reliability_weight=payload.reliability_weight,
        enabled=payload.enabled,
    )
    db.add(src)
    await db.flush()
    state = SourceSyncState(source_id=src.id)
    db.add(state)
    await db.commit()
    await db.refresh(src)
    return _source_to_out(src, state)


@router.get("/{source_id}", response_model=SourceOut, dependencies=[Depends(require_consumer_auth)])
async def get_source(source_id: int, db: AsyncSession = Depends(get_db)) -> SourceOut:
    src = await db.get(Source, source_id)
    if src is None or src.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Source not found")
    state = await db.get(SourceSyncState, source_id)
    return _source_to_out(src, state)


@router.patch("/{source_id}", response_model=SourceOut, dependencies=[Depends(require_admin_auth)])
async def update_source(
    source_id: int,
    payload: SourceUpdate,
    db: AsyncSession = Depends(get_db),
) -> SourceOut:
    src = await db.get(Source, source_id)
    if src is None or src.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Source not found")

    updates = payload.model_dump(exclude_unset=True)
    if "config_json" in updates and updates["config_json"] is not None:
        try:
            connector = connector_registry.get(src.source_type)
            connector.validate_config(updates["config_json"])
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Invalid source config: {exc}") from exc

    for field, val in updates.items():
        setattr(src, field, val)
    await db.commit()
    await db.refresh(src)
    state = await db.get(SourceSyncState, source_id)
    return _source_to_out(src, state)


@router.delete(
    "/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin_auth)],
)
async def delete_source(source_id: int, db: AsyncSession = Depends(get_db)) -> None:
    """Soft-delete a source so historical events remain auditable."""
    src = await db.get(Source, source_id)
    if src is None or src.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Source not found")
    src.enabled = False
    src.deleted_at = datetime.now(UTC)
    await db.commit()


@router.post(
    "/{source_id}/validate",
    response_model=ConnectorHealth,
    dependencies=[Depends(require_admin_auth)],
)
async def validate_source_connectivity(
    source_id: int,
    db: AsyncSession = Depends(get_db),
) -> ConnectorHealth:
    src = await db.get(Source, source_id)
    if src is None or src.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Source not found")
    connector = connector_registry.get(src.source_type)
    ctx = SourceContext(
        source_id=src.id,
        organization_id=src.organization_id,
        source_type=src.source_type,
        name=src.name,
        config=src.config_json or {},
    )
    async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
        return await connector.health_check(ctx, client)
