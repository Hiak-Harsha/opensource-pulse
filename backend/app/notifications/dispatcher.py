"""Opt-in notification channel adapters (Discord webhook, generic webhook, in-app log)."""

from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import validate_public_url
from app.models.operations import NotificationDelivery


class BaseNotificationAdapter(ABC):
    channel: str

    @abstractmethod
    async def send(self, target: str, title: str, summary: str, source_url: str) -> dict[str, Any]:
        """Deliver notification to the target channel."""


class DiscordWebhookAdapter(BaseNotificationAdapter):
    channel = "discord"

    async def send(self, target: str, title: str, summary: str, source_url: str) -> dict[str, Any]:
        validate_public_url(target)
        payload = {
            "content": f"**{title}**\n{summary[:400]}\n<{source_url}>",
        }
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(target, json=payload)
            resp.raise_for_status()
            return {"http_status": resp.status_code}


async def record_opt_in_notification(
    db: AsyncSession,
    *,
    channel: str,
    event_type: str,
    idempotency_key: str,
    target: str,
    payload: dict[str, Any],
    adapter: BaseNotificationAdapter | None = None,
) -> NotificationDelivery:
    """Send and persist an opt-in notification delivery record."""
    delivery = NotificationDelivery(
        channel=channel,
        event_type=event_type,
        idempotency_key=idempotency_key,
        target=target,
        payload=payload,
        status="pending",
    )
    db.add(delivery)
    if adapter is not None:
        try:
            res = await adapter.send(
                target,
                str(payload.get("title", event_type)),
                str(payload.get("summary", "")),
                str(payload.get("source_url", "")),
            )
            delivery.status = "delivered"
            delivery.attempts = 1
            delivery.last_http_status = res.get("http_status")
            delivery.delivered_at = datetime.now(UTC)
        except Exception as exc:
            delivery.status = "retrying"
            delivery.attempts = 1
            delivery.last_error = str(exc)[:500]
    await db.commit()
    return delivery
