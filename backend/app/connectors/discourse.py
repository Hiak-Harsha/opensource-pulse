"""Discourse public JSON connector."""

import time
from datetime import datetime
from typing import Any

import httpx
from dateutil import parser as date_parser
from pydantic import BaseModel, Field, field_validator

from app.connectors.base import (
    BaseConnector,
    ConnectorError,
    ConnectorHealth,
    ConnectorMetadata,
    FetchResult,
    NormalizedEvent,
    SourceContext,
)
from app.core.security import validate_public_url


class DiscourseConfig(BaseModel):
    base_url: str
    categories: list[str] = Field(default_factory=list)
    max_pages: int = Field(default=1, ge=1, le=5)

    @field_validator("base_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return validate_public_url(v).rstrip("/")


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return date_parser.isoparse(value)
    except Exception:
        return None


class DiscourseConnector(BaseConnector):
    connector_type = "discourse"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="Discourse Forum",
            description="Monitors official public Discourse JSON endpoints (/latest.json).",
            config_schema=DiscourseConfig.model_json_schema(),
            supports_conditional_requests=True,
            supports_pagination=True,
        )

    def validate_config(self, config: dict[str, Any]) -> DiscourseConfig:
        return DiscourseConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        page = int(cursor) if cursor and cursor.isdigit() else 0
        url = f"{cfg.base_url}/latest.json"
        params = {"page": page} if page > 0 else {}
        headers: dict[str, str] = {"Accept": "application/json"}
        if source.etag and page == 0:
            headers["If-None-Match"] = source.etag
        if source.last_modified and page == 0:
            headers["If-Modified-Since"] = source.last_modified

        resp = await client.get(url, params=params, headers=headers)
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        if resp.status_code == 429:
            retry_after = int(resp.headers.get("Retry-After", "60"))
            raise ConnectorError(
                "Discourse rate limit exceeded",
                http_status=429,
                retryable=True,
                retry_after_seconds=retry_after,
            )
        if resp.status_code >= 400:
            raise ConnectorError(
                f"Discourse returned HTTP {resp.status_code}",
                http_status=resp.status_code,
                retryable=resp.status_code >= 500,
            )

        data = resp.json()
        topic_list = data.get("topic_list") or {}
        topics = topic_list.get("topics") or []
        users_by_id = {
            u.get("id"): u.get("username") for u in (data.get("users") or []) if isinstance(u, dict)
        }

        enriched_items: list[dict[str, Any]] = []
        for t in topics:
            if not isinstance(t, dict) or t.get("id") is None:
                continue
            item = dict(t)
            item["_base_url"] = cfg.base_url
            posters = t.get("posters") or []
            if posters and isinstance(posters[0], dict):
                uid = posters[0].get("user_id")
                item["_author"] = users_by_id.get(uid)
            enriched_items.append(item)

        more_url = topic_list.get("more_topics_url")
        next_cursor = str(page + 1) if more_url and (page + 1) < cfg.max_pages else None

        return FetchResult(
            items=enriched_items,
            next_cursor=next_cursor,
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        topic_id = str(raw_item["id"])
        slug = raw_item.get("slug") or "topic"
        base_url = str(raw_item.get("_base_url") or source.config.get("base_url", "")).rstrip("/")
        source_url = f"{base_url}/t/{slug}/{topic_id}"
        title = str(raw_item.get("title") or raw_item.get("fancy_title") or f"Topic #{topic_id}")
        excerpt = str(raw_item.get("excerpt") or "")
        tags = raw_item.get("tags") or []

        return NormalizedEvent(
            external_item_id=f"discourse:topic:{topic_id}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="forum_topic",
            title=title[:1000],
            body=excerpt,
            author=raw_item.get("_author"),
            source_url=source_url,
            published_at=_parse_dt(raw_item.get("created_at")),
            updated_at=_parse_dt(raw_item.get("bumped_at") or raw_item.get("last_posted_at")),
            raw_metadata={
                "category_id": raw_item.get("category_id"),
                "tags": tags,
                "posts_count": raw_item.get("posts_count"),
                "reply_count": raw_item.get("reply_count"),
                "views": raw_item.get("views"),
                "pinned": raw_item.get("pinned", False),
                "closed": raw_item.get("closed", False),
            },
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        cfg = self.validate_config(source.config)
        t0 = time.monotonic()
        try:
            resp = await client.get(f"{cfg.base_url}/latest.json")
            latency = int((time.monotonic() - t0) * 1000)
            return ConnectorHealth(
                healthy=resp.status_code == 200,
                http_status=resp.status_code,
                latency_ms=latency,
                message="OK" if resp.status_code == 200 else f"HTTP {resp.status_code}",
            )
        except Exception as exc:
            latency = int((time.monotonic() - t0) * 1000)
            return ConnectorHealth(healthy=False, latency_ms=latency, message=str(exc))
