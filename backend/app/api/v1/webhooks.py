"""Outbound webhook subscription and delivery log endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthContext, assert_owner_access, require_admin_auth
from app.core.security import SSRFError, validate_public_url
from app.db.session import get_db
from app.models.operations import NotificationDelivery, WebhookSubscription
from app.schemas.api import WebhookCreate, WebhookOut

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.get("", response_model=list[WebhookOut], dependencies=[Depends(require_admin_auth)])
async def list_webhooks(db: AsyncSession = Depends(get_db)) -> list[WebhookOut]:
    rows = (
        (await db.execute(select(WebhookSubscription).order_by(WebhookSubscription.id.asc())))
        .scalars()
        .all()
    )
    return [
        WebhookOut(
            id=w.id,
            name=w.name,
            target_url=w.target_url,
            event_types=w.event_types or [],
            enabled=w.enabled,
            created_at=w.created_at,
        )
        for w in rows
    ]


@router.post(
    "",
    response_model=WebhookOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_auth)],
)
async def create_webhook(
    payload: WebhookCreate,
    db: AsyncSession = Depends(get_db),
) -> WebhookOut:
    try:
        validated_url = validate_public_url(payload.target_url)
    except SSRFError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    sub = WebhookSubscription(
        name=payload.name,
        target_url=validated_url,
        event_types=payload.event_types,
        enabled=payload.enabled,
    )
    db.add(sub)
    await db.commit()
    await db.refresh(sub)
    return WebhookOut(
        id=sub.id,
        name=sub.name,
        target_url=sub.target_url,
        event_types=sub.event_types or [],
        enabled=sub.enabled,
        created_at=sub.created_at,
    )


@router.delete(
    "/{webhook_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_webhook(
    webhook_id: int,
    auth: AuthContext = Depends(require_admin_auth),
    db: AsyncSession = Depends(get_db),
) -> None:
    sub = await db.get(WebhookSubscription, webhook_id)
    if sub is None:
        raise HTTPException(status_code=404, detail="Webhook subscription not found")
    assert_owner_access(auth, sub.owner_id)
    await db.delete(sub)
    await db.commit()


@router.get("/deliveries", dependencies=[Depends(require_admin_auth)])
async def list_webhook_deliveries(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    rows = (
        (
            await db.execute(
                select(NotificationDelivery)
                .order_by(NotificationDelivery.id.desc())
                .limit(min(limit, 200))
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": d.id,
            "channel": d.channel,
            "event_type": d.event_type,
            "idempotency_key": d.idempotency_key,
            "status": d.status,
            "attempts": d.attempts,
            "last_http_status": d.last_http_status,
            "last_error": d.last_error,
            "created_at": d.created_at,
            "delivered_at": d.delivered_at,
        }
        for d in rows
    ]
