"""Official GSoC announcement connector (uses official machine-readable feeds/JSON only)."""

from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.connectors.base import (
    ConnectorMetadata,
    NormalizedEvent,
    SourceContext,
)
from app.connectors.web_feed import WebFeedConnector
from app.core.security import validate_public_url


class OfficialGSoCConfig(BaseModel):
    url: str
    cycle_year: int = Field(default=2027, ge=2020, le=2035)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        return validate_public_url(v)


class OfficialGSoCAnnouncementConnector(WebFeedConnector):
    """Monitors official public GSoC RSS/Atom/JSON feeds without scraping HTML pages."""

    connector_type = "gsoc_announcements"

    @classmethod
    def get_connector_metadata(cls) -> ConnectorMetadata:
        return ConnectorMetadata(
            connector_type=cls.connector_type,
            display_name="Official GSoC Announcements",
            description=(
                "Monitors explicitly configured official GSoC RSS/Atom/JSON feeds. "
                "Distinguishes confirmed current-cycle announcements from historical items."
            ),
            config_schema=OfficialGSoCConfig.model_json_schema(),
            supports_pagination=False,
        )

    def validate_config(self, config: dict[str, Any]) -> OfficialGSoCConfig:  # type: ignore[override]
        return OfficialGSoCConfig.model_validate(config)

    def normalize(self, raw_item: dict[str, Any], source: SourceContext) -> NormalizedEvent:
        event = super().normalize(raw_item, source)
        cfg = self.validate_config(source.config)
        text_lower = f"{event.title} {event.body}".lower()
        is_current_cycle = str(cfg.cycle_year) in text_lower
        event.event_type = "gsoc_announcement"
        event.raw_metadata["cycle_year"] = cfg.cycle_year
        event.raw_metadata["verification_status"] = (
            "confirmed_current_cycle" if is_current_cycle else "historical_or_unconfirmed"
        )
        return event
