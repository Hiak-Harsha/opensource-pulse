"""Formal connector abstraction and registry."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

import httpx
from pydantic import BaseModel, Field


class ConnectorMetadata(BaseModel):
    connector_type: str
    display_name: str
    description: str
    config_schema: dict[str, Any]
    supports_conditional_requests: bool = True
    supports_pagination: bool = True
    requires_auth_optional: bool = False


class SourceContext(BaseModel):
    source_id: int
    organization_id: str
    source_type: str
    name: str
    config: dict[str, Any] = Field(default_factory=dict)
    etag: str | None = None
    last_modified: str | None = None
    pagination_cursor: str | None = None


class NormalizedEvent(BaseModel):
    external_item_id: str
    source_id: int
    organization_id: str
    event_type: str
    title: str
    body: str = ""
    author: str | None = None
    source_url: str
    published_at: datetime | None = None
    updated_at: datetime | None = None
    language: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class FetchResult(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list)
    next_cursor: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    http_status: int | None = None
    not_modified: bool = False
    rate_limit_remaining: int | None = None
    rate_limit_reset_at: datetime | None = None
    retry_after_seconds: int | None = None


class ConnectorHealth(BaseModel):
    healthy: bool
    http_status: int | None = None
    latency_ms: int | None = None
    message: str = "OK"


class ConnectorError(Exception):
    """Base error raised by connectors."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int | None = None,
        retryable: bool = True,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(message)
        self.http_status = http_status
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


class BaseConnector(ABC):
    """Abstract base class for all public community data connectors."""

    connector_type: str = ""

    @classmethod
    @abstractmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        """Return static metadata describing this connector."""

    @abstractmethod
    def validate_config(self, config: dict[str, Any]) -> BaseModel:
        """Validate connector-specific configuration and return typed config."""

    @abstractmethod
    async def fetch_items(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
        cursor: str | None = None,
    ) -> FetchResult:
        """Fetch raw items from the external public source."""

    @abstractmethod
    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        """Normalize a raw source item into a NormalizedEvent."""

    @abstractmethod
    async def health_check(
        self,
        source: SourceContext,
        client: httpx.AsyncClient,
    ) -> ConnectorHealth:
        """Check connectivity and validity of the configured source."""


class ConnectorRegistry:
    """Central registry mapping source_type strings to BaseConnector instances."""

    def __init__(self) -> None:
        self._connectors: dict[str, BaseConnector] = {}

    def register(self, connector: BaseConnector) -> None:
        if not connector.connector_type:
            raise ValueError("Connector must define connector_type")
        self._connectors[connector.connector_type] = connector

    def get(self, source_type: str) -> BaseConnector:
        if source_type not in self._connectors:
            raise KeyError(f"Unsupported connector type: {source_type!r}")
        return self._connectors[source_type]

    def list_metadata(self) -> list[ConnectorMetadata]:
        return [c.get_connector_metadata() for c in self._connectors.values()]

    def supported_types(self) -> list[str]:
        return sorted(self._connectors.keys())


registry = ConnectorRegistry()
