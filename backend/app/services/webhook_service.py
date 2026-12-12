"""Outbound HMAC-signed webhook delivery and notification service."""

import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.security import sign_webhook_payload, validate_public_url
from app.models.operations import NotificationDelivery, WebhookSubscription

logger = get_logger(__name__)


async def enqueue_webhook_events(
    db: AsyncSession,
    *,
    event_type: str,
    payload: dict[str, Any],
    dedup_key: str,
) -> int:
    """Queue outbound webhook deliveries for all enabled matching subscriptions."""
    subs = (
        (await db.execute(select(WebhookSubscription).where(WebhookSubscription.enabled.is_(True))))
        .scalars()
        .all()
    )
    queued = 0
    for sub in subs:
        if sub.event_types and event_type not in sub.event_types:
            continue
        idem_raw = f"{sub.id}:{event_type}:{dedup_key}"
        idem_key = hashlib.sha256(idem_raw.encode("utf-8")).hexdigest()
        existing = (
            await db.execute(
                select(NotificationDelivery).where(NotificationDelivery.idempotency_key == idem_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            continue
        db.add(
            NotificationDelivery(
                channel="webhook",
                event_type=event_type,
                idempotency_key=idem_key,
                target=sub.target_url,
                payload={
                    "id": str(uuid.uuid4()),
                    "event_type": event_type,
                    "timestamp": datetime.now(UTC).isoformat(),
                    "data": payload,
                },
                status="pending",
            )
        )
        queued += 1
    return queued


async def dispatch_pending_webhooks(db: AsyncSession, *, max_batch: int = 20) -> dict[str, int]:
    """Attempt delivery of pending/retrying webhooks with HMAC signatures and exponential backoff."""
    settings = get_settings()
    now = datetime.now(UTC)
    stmt = (
        select(NotificationDelivery)
        .where(
            NotificationDelivery.channel == "webhook",
            NotificationDelivery.status.in_(["pending", "retrying"]),
        )
        .order_by(NotificationDelivery.id.asc())
        .limit(max_batch)
    )
    deliveries = (await db.execute(stmt)).scalars().all()
    delivered = 0
    retrying = 0
    dead_letter = 0

    async with httpx.AsyncClient(timeout=5.0) as client:
        for d in deliveries:
            if d.next_retry_at and d.next_retry_at > now:
                continue
            try:
                validate_public_url(d.target)
                body_bytes = json.dumps(d.payload, default=str).encode("utf-8")
                ts = str(int(now.timestamp()))
                sig = sign_webhook_payload(settings.webhook_signing_secret, body_bytes, ts)
                resp = await client.post(
                    d.target,
                    content=body_bytes,
                    headers={
                        "Content-Type": "application/json",
                        "X-Sentinel-Signature": sig,
                        "X-Sentinel-Event": d.event_type,
                        "X-Sentinel-Delivery-Id": d.idempotency_key,
                    },
                )
                d.attempts += 1
                d.last_http_status = resp.status_code
                if 200 <= resp.status_code < 300:
                    d.status = "delivered"
                    d.delivered_at = datetime.now(UTC)
                    d.last_error = None
                    delivered += 1
                else:
                    raise RuntimeError(f"HTTP {resp.status_code}")
            except Exception as exc:
                d.attempts += 1 if d.last_http_status is None else 0
                d.last_error = str(exc)[:500]
                if d.attempts >= 5:
                    d.status = "dead_letter"
                    dead_letter += 1
                else:
                    backoff = min(3600, 15 * (2 ** (d.attempts - 1)))
                    d.status = "retrying"
                    d.next_retry_at = datetime.now(UTC) + timedelta(seconds=backoff)
                    retrying += 1
            await asyncio.sleep(0)

    await db.commit()
    return {"delivered": delivered, "retrying": retrying, "dead_letter": dead_letter}
