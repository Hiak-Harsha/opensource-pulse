"""PyPI JSON API connector for tracking Python package releases."""

import re
import time
from datetime import datetime
from typing import Any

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

PYPI_PKG_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class PyPIConfig(BaseModel):
    package: str

    @field_validator("package")
    @classmethod
    def _validate_pkg(cls, v: str) -> str:
        v = v.strip()
        if not PYPI_PKG_RE.match(v):
            raise ValueError("Invalid PyPI package name")
        return v


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        return date_parser.isoparse(val)
    except Exception:
        return None


class PyPIReleasesConnector(BaseConnector):
    connector_type = "pypi_releases"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="PyPI Package Releases",
            description="Monitors official PyPI JSON API (https://pypi.org/pypi/<pkg>/json) for new package releases.",
            config_schema=PyPIConfig.model_json_schema(),
            supports_pagination=False,
        )

    def validate_config(self, config: dict[str, Any]) -> PyPIConfig:
        return PyPIConfig.model_validate(config)

    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        cfg = self.validate_config(source.config)
        url = f"https://pypi.org/pypi/{cfg.package}/json"
        headers: dict[str, str] = {"Accept": "application/json"}
        if source.etag:
            headers["If-None-Match"] = source.etag
        if source.last_modified:
            headers["If-Modified-Since"] = source.last_modified

        resp = await client.get(url, headers=headers)
        if resp.status_code == 304:
            return FetchResult(http_status=304, not_modified=True)
        if resp.status_code >= 400:
            raise ConnectorError(
                f"PyPI returned HTTP {resp.status_code}",
                http_status=resp.status_code,
                retryable=resp.status_code >= 500 or resp.status_code == 429,
            )

        data = resp.json()
        info = data.get("info") or {}
        version = str(info.get("version") or "")
        releases = data.get("releases") or {}
        files = releases.get(version) or []
        upload_time = (
            files[0].get("upload_time_iso_8601") if files and isinstance(files[0], dict) else None
        )

        if not version:
            return FetchResult(items=[], http_status=resp.status_code)

        return FetchResult(
            items=[
                {
                    "package": cfg.package,
                    "version": version,
                    "summary": info.get("summary") or "",
                    "author": info.get("author") or info.get("maintainer"),
                    "project_url": info.get("project_url")
                    or f"https://pypi.org/project/{cfg.package}/{version}/",
                    "requires_python": info.get("requires_python"),
                    "upload_time": upload_time,
                }
            ],
            etag=resp.headers.get("ETag"),
            last_modified=resp.headers.get("Last-Modified"),
            http_status=resp.status_code,
        )

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        pkg = str(raw_item["package"])
        ver = str(raw_item["version"])
        return NormalizedEvent(
            external_item_id=f"pypi:{pkg}:{ver}",
            source_id=source.source_id,
            organization_id=source.organization_id,
            event_type="package_release",
            title=f"[PyPI] {pkg} {ver} released"[:1000],
            body=str(raw_item.get("summary") or ""),
            author=raw_item.get("author"),
            source_url=str(raw_item.get("project_url") or f"https://pypi.org/project/{pkg}/{ver}/"),
            published_at=_parse_dt(raw_item.get("upload_time")),
            updated_at=_parse_dt(raw_item.get("upload_time")),
            raw_metadata={
                "package": pkg,
                "version": ver,
                "requires_python": raw_item.get("requires_python"),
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
            resp = await client.get(f"https://pypi.org/pypi/{cfg.package}/json")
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
