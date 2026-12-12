"""YAML/JSON configuration loader and exporter for organizations and sources."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization, Source
from app.models.sync import SourceSyncState


class SourceConfigItem(BaseModel):
    name: str | None = None
    type: str
    polling_interval: int = Field(default=300, ge=30, le=86400)
    enabled: bool = True
    reliability_weight: float = Field(default=0.85, ge=0.0, le=1.0)
    base_url: str | None = None
    repository: str | None = None
    url: str | None = None
    labels: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    extra: dict[str, Any] = Field(default_factory=dict)

    def to_config_json(self) -> dict[str, Any]:
        cfg: dict[str, Any] = dict(self.extra)
        if self.base_url:
            cfg["base_url"] = self.base_url
        if self.repository:
            cfg["repository"] = self.repository
        if self.url:
            cfg["url"] = self.url
        if self.labels:
            cfg["labels"] = self.labels
        if self.categories:
            cfg["categories"] = self.categories
        return cfg


class OrganizationConfigItem(BaseModel):
    id: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    website: str | None = None
    enabled: bool = True
    tags: list[str] = Field(default_factory=list)
    sources: list[SourceConfigItem] = Field(default_factory=list)


class OrganizationsConfigFile(BaseModel):
    organizations: list[OrganizationConfigItem] = Field(default_factory=list)


async def import_organizations_yaml(
    db: AsyncSession,
    yaml_path: Path,
    *,
    overwrite_existing: bool = False,
) -> dict[str, int]:
    """Import organizations and sources from YAML without overwriting runtime changes unless requested."""
    raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    parsed = OrganizationsConfigFile.model_validate(raw)

    orgs_created = 0
    sources_created = 0
    orgs_skipped = 0

    for org_cfg in parsed.organizations:
        existing_org = await db.get(Organization, org_cfg.id)
        if existing_org is None:
            org = Organization(
                id=org_cfg.id,
                name=org_cfg.name,
                description=org_cfg.description,
                website=org_cfg.website,
                enabled=org_cfg.enabled,
                tags=org_cfg.tags,
            )
            db.add(org)
            orgs_created += 1
        elif overwrite_existing:
            existing_org.name = org_cfg.name
            existing_org.description = org_cfg.description
            existing_org.website = org_cfg.website
            existing_org.enabled = org_cfg.enabled
            existing_org.tags = org_cfg.tags
        else:
            orgs_skipped += 1

        existing_sources_res = await db.execute(
            select(Source).where(
                Source.organization_id == org_cfg.id,
                Source.deleted_at.is_(None),
            )
        )
        existing_sources = existing_sources_res.scalars().all()
        existing_keys = {
            (s.source_type, _source_identity_key(s.config_json)) for s in existing_sources
        }

        for src_cfg in org_cfg.sources:
            cfg_json = src_cfg.to_config_json()
            ident = _source_identity_key(cfg_json)
            if (src_cfg.type, ident) in existing_keys:
                continue
            src = Source(
                organization_id=org_cfg.id,
                name=src_cfg.name or f"{org_cfg.name} ({src_cfg.type})",
                source_type=src_cfg.type,
                config_json=cfg_json,
                polling_interval=src_cfg.polling_interval,
                reliability_weight=src_cfg.reliability_weight,
                enabled=src_cfg.enabled,
            )
            db.add(src)
            await db.flush()
            db.add(SourceSyncState(source_id=src.id))
            sources_created += 1

    await db.commit()
    return {
        "organizations_created": orgs_created,
        "organizations_skipped": orgs_skipped,
        "sources_created": sources_created,
    }


async def export_organizations_yaml(db: AsyncSession) -> str:
    """Export active organizations and sources as YAML."""
    orgs_res = await db.execute(
        select(Organization).where(Organization.deleted_at.is_(None)).order_by(Organization.id)
    )
    orgs = orgs_res.scalars().all()
    payload: list[dict[str, Any]] = []
    for org in orgs:
        src_res = await db.execute(
            select(Source).where(Source.organization_id == org.id, Source.deleted_at.is_(None))
        )
        sources = src_res.scalars().all()
        src_list = []
        for s in sources:
            item: dict[str, Any] = {
                "name": s.name,
                "type": s.source_type,
                "polling_interval": s.polling_interval,
                "enabled": s.enabled,
            }
            item.update(s.config_json or {})
            src_list.append(item)
        payload.append(
            {
                "id": org.id,
                "name": org.name,
                "description": org.description,
                "website": org.website,
                "enabled": org.enabled,
                "tags": org.tags,
                "sources": src_list,
            }
        )
    return yaml.safe_dump({"organizations": payload}, sort_keys=False)


def _source_identity_key(cfg: dict[str, Any]) -> str:
    return str(cfg.get("base_url") or cfg.get("repository") or cfg.get("url") or "")
