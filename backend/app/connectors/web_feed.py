"""WebFeed connector supporting RSS 2.0, Atom, and JSON Feed 1.1."""

import time
from datetime import datetime
from typing import Any
from xml.etree.ElementTree import Element

import defusedxml.ElementTree as DET
import httpx
from dateutil import parser as date_parser
from pydantic import BaseModel, field_validator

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


class WebFeedConfig(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return validate_public_url(v)


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return date_parser.parse(val)
    except Exception:
        return None


def _text(el: Element | None) -> str:
    if el is None or el.text is None:
        return ""
    return el.text.strip()


def _parse_rss_or_atom(xml_text: str) -> list[dict[str, Any]]:
    root = DET.fromstring(xml_text)
    tag = root.tag.lower()
    items: list[dict[str, Any]] = []

    # RSS 2.0
    if tag.endswith("rss") or root.find("channel") is not None:
        channel = root.find("channel")
        if channel is None:
            return []
        for item in channel.findall("item"):
            guid = _text(item.find("guid")) or _text(item.find("link")) or _text(item.find("title"))
            items.append(
                {
                    "id": guid,
                    "title": _text(item.find("title")),
                    "link": _text(item.find("link")),
                    "summary": _text(item.find("description")),
                    "author": _text(item.find("author")) or None,
                    "published": _text(item.find("pubDate")) or None,
                    "feed_format": "rss",
                }
            )
        return items

    # Atom
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}", 1)[0] + "}"
    for entry in root.findall(f"{ns}entry"):
        link_el = entry.find(f"{ns}link")
        link = link_el.attrib.get("href", "") if link_el is not None else ""
        entry_id = _text(entry.find(f"{ns}id")) or link or _text(entry.find(f"{ns}title"))
        author_el = entry.find(f"{ns}author/{ns}name")
        content_el = entry.find(f"{ns}content") or entry.find(f"{ns}summary")
        items.append(
            {
                "id": entry_id,
                "title": _text(entry.find(f"{ns}title")),
                "link": link,
                "summary": _text(content_el),
                "author": _text(author_el) or None,
                "published": _text(entry.find(f"{ns}published"))
                or _text(entry.find(f"{ns}updated"))
                or None,
                "updated": _text(entry.find(f"{ns}updated")) or None,
                "feed_format": "atom",
            }
        )
    return items


def _parse_json_feed(data: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in data.get("items") or []:
        if not isinstance(item, dict):
            continue
        author_name = None
        if isinstance(item.get("author"), dict):
            author_name = item["author"].get("name")
        elif isinstance(item.get("authors"), list) and item["authors"]:
            first = item["authors"][0]
            if isinstance(first, dict):
                author_name = first.get("name")
        out.append(
            {
                "id": str(item.get("id") or item.get("url") or item.get("title") or ""),
                "title": str(item.get("title") or "Untitled Feed Item"),
                "link": str(item.get("url") or item.get("external_url") or ""),
                "summary": str(
                    item.get("content_text")
                    or item.get("summary")
                    or item.get("content_html")
                    or ""
                ),
                "author": author_name,
                "published": item.get("date_published"),
                "updated": item.get("date_modified"),
                "feed_format": "json_feed",
            }
        )
    return out


class WebFeedConnector(BaseConnector):
    connector_type = "web_feed"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="Web Feed (RSS / Atom / JSON Feed)",
            description="Monitors official RSS, Atom, and JSON Feed endpoints with XXE & SSRF protection.",
            config_schema=WebFeedConfig.model_json_schema(),
            supports_pagination=False,
        )

    def validate_config(self, config: dict[str, Any]) -> WebFeedConfig:
        return WebFeedConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        headers: dict[str, str] = {
            "Accept": "application/feed+json, application/rss+xml, application/atom+xml, application/xml, text/xml"
        }
        if source.etag:
            headers["If-None-Match"] = source.etag
        if source.last_modified:
            headers["If-Modified-Since"] = source.last_modified

        resp = await client.get(cfg.url, headers=headers)
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        if resp.status_code >= 400:
            raise ConnectorError(
                f"Feed returned HTTP {resp.status_code}",
                http_status=resp.status_code,
                retryable=resp.status_code >= 500 or resp.status_code == 429,
            )

        ctype = resp.headers.get("Content-Type", "").lower()
        text = resp.text.strip()
        try:
            if "json" in ctype or text.startswith("{"):
                items = _parse_json_feed(resp.json())
            else:
                items = _parse_rss_or_atom(text)
        except Exception as exc:
            raise ConnectorError(
                f"Malformed feed payload: {exc}",
                http_status=resp.status_code,
                retryable=False,
            ) from exc

        return FetchResult(
            items=[i for i in items if i.get("id")],
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        item_id = str(raw_item["id"])
        return NormalizedEvent(
            external_item_id=f"feed:{item_id[:200]}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="announcement",
            title=str(raw_item.get("title") or "Feed Update")[:1000],
            body=str(raw_item.get("summary") or ""),
            author=raw_item.get("author"),
            source_url=str(raw_item.get("link") or source.config.get("url", "")),
            published_at=_parse_dt(raw_item.get("published")),
            updated_at=_parse_dt(raw_item.get("updated") or raw_item.get("published")),
            raw_metadata={"feed_format": raw_item.get("feed_format", "unknown")},
        )

    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        cfg = self.validate_config(source.config)
        t0 = time.monotonic()
        try:
            resp = await client.get(cfg.url)
            latency = int((time.monotonic() - t0) * 1000)
            return ConnectorHealth(
                healthy=resp.status_code == 200,
                http_status=resp.status_code,
                latency_ms=latency,
                message="OK" if resp.status_code == 200 else f"HTTP {resp.status_code}",
            )
        except Exception as exc:
            return ConnectorHealth(
                healthy=False,
                latency_ms=int((time.monotonic() - t0) * 1000),
                message=str(exc),
            )
