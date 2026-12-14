"""Asynchronous ingestion, normalization, deduplication, and change-detection engine."""

import asyncio
import random
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.base import AIAnalysisResult, AIContext
from app.ai.engine import IntelligenceEngine
from app.connectors import registry as connector_registry
from app.connectors.base import ConnectorError, FetchResult, NormalizedEvent, SourceContext
from app.core.config import get_settings
from app.core.events_bus import event_bus
from app.core.logging import get_logger
from app.intelligence.hashing import compute_content_hash, summarize_change
from app.intelligence.ranking import compute_explainable_score
from app.models.event import Event, EventVersion
from app.models.intelligence import Entity, EntityRelationship, Opportunity, Signal
from app.models.organization import Organization, Repository, Source
from app.models.sync import SourceSyncState, SyncRun
from app.services.webhook_service import enqueue_webhook_events

logger = get_logger(__name__)

# Per-source in-process locks prevent overlapping syncs for the same source
_source_locks: dict[int, asyncio.Lock] = {}
# Global sync lock prevents concurrent manual + scheduled runs from contending on SQLite write locks
_global_sync_lock = asyncio.Lock()


def is_sync_running() -> bool:
    return _global_sync_lock.locked()


def _get_source_lock(source_id: int) -> asyncio.Lock:
    if source_id not in _source_locks:
        _source_locks[source_id] = asyncio.Lock()
    return _source_locks[source_id]


async def _fetch_with_retries(
    connector: Any,
    ctx: SourceContext,
    client: httpx.AsyncClient,
    cursor: str | None = None,
    max_retries: int = 2,
) -> FetchResult:
    """Fetch from connector with exponential backoff + jitter for transient failures."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return await connector.fetch_items(ctx, client, cursor=cursor)
        except ConnectorError as exc:
            last_exc = exc
            if not exc.retryable or attempt >= max_retries:
                raise
            delay = exc.retry_after_seconds if exc.retry_after_seconds else (0.5 * (2**attempt))
            delay = min(float(delay), 5.0) + random.uniform(0.05, 0.25)
            await asyncio.sleep(delay)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt >= max_retries:
                raise ConnectorError(f"Network error: {exc}", retryable=True) from exc
            await asyncio.sleep(0.4 * (2**attempt) + random.uniform(0.05, 0.2))
    raise ConnectorError(f"Exhausted retries: {last_exc}")


class IngestionService:
    """Coordinates concurrent source fetching and transactional DB persistence."""

    def __init__(self, intelligence_engine: IntelligenceEngine | None = None) -> None:
        self.intelligence_engine = intelligence_engine or IntelligenceEngine()

    async def run_sync(
        self,
        db: AsyncSession,
        *,
        trigger_type: str = "manual",
        organization_id: str | None = None,
        source_id: int | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> SyncRun:
        """Execute a synchronization run across matching enabled sources."""
        async with _global_sync_lock:
            return await self._run_sync_locked(
                db,
                trigger_type=trigger_type,
                organization_id=organization_id,
                source_id=source_id,
                http_client=http_client,
            )

    async def _run_sync_locked(
        self,
        db: AsyncSession,
        *,
        trigger_type: str = "manual",
        organization_id: str | None = None,
        source_id: int | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> SyncRun:
        settings = get_settings()
        run_id = str(uuid.uuid4())
        scope_type = "source" if source_id else ("organization" if organization_id else "all")
        scope_id = str(source_id or organization_id or "") or None

        sync_run = SyncRun(
            id=run_id,
            trigger_type=trigger_type,
            scope_type=scope_type,
            scope_id=scope_id,
            status="running",
            started_at=datetime.now(UTC),
        )
        db.add(sync_run)
        await db.commit()

        stmt = (
            select(Source, Organization)
            .join(Organization, Source.organization_id == Organization.id)
            .where(
                Source.enabled.is_(True),
                Source.deleted_at.is_(None),
                Organization.enabled.is_(True),
                Organization.deleted_at.is_(None),
            )
        )
        if organization_id:
            stmt = stmt.where(Source.organization_id == organization_id)
        if source_id:
            stmt = stmt.where(Source.id == source_id)

        rows = (await db.execute(stmt)).all()
        sync_run.sources_total = len(rows)

        if not rows:
            sync_run.status = "completed"
            sync_run.finished_at = datetime.now(UTC)
            sync_run.duration_ms = 0
            await db.commit()
            return sync_run

        # Pre-load sync states sequentially so concurrent fetch tasks never share AsyncSession
        source_contexts: list[tuple[Source, Organization, SourceContext, datetime | None]] = []
        for src, org in rows:
            state = await self._get_or_create_sync_state(db, src.id)
            ctx = SourceContext(
                source_id=src.id,
                organization_id=org.id,
                source_type=src.source_type,
                name=src.name,
                config=src.config_json or {},
                etag=state.etag,
                last_modified=state.last_modified,
                pagination_cursor=state.pagination_cursor,
            )
            source_contexts.append((src, org, ctx, state.circuit_open_until))
        await db.commit()  # Release any SQLite read/write lock before concurrent HTTP I/O

        sem = asyncio.Semaphore(settings.sync_concurrency_limit)
        own_client = http_client is None
        client = http_client or httpx.AsyncClient(
            timeout=httpx.Timeout(settings.source_timeout_seconds),
            follow_redirects=True,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )

        # Fetch concurrently (pure network I/O), then persist sequentially (safe for SQLite & Postgres)
        async def _fetch_one(
            src: Source,
            org: Organization,
            ctx: SourceContext,
            circuit_open_until: datetime | None,
        ) -> dict[str, Any]:
            async with sem:
                lock = _get_source_lock(src.id)
                async with lock:
                    return await self._fetch_source_items(src, org, ctx, circuit_open_until, client)

        try:
            fetch_results = await asyncio.gather(
                *[
                    _fetch_one(src, org, ctx, circuit_open_until)
                    for src, org, ctx, circuit_open_until in source_contexts
                ],
                return_exceptions=False,
            )
        finally:
            if own_client:
                await client.aclose()

        errors: list[dict[str, Any]] = []
        for res in fetch_results:
            src: Source = res["source"]
            org: Organization = res["org"]
            state = await self._get_or_create_sync_state(db, src.id)
            state.last_attempted_sync_at = datetime.now(UTC)
            state.last_duration_ms = res["duration_ms"]
            state.next_scheduled_sync_at = datetime.now(UTC) + timedelta(
                seconds=src.polling_interval
            )

            if res["error"]:
                sync_run.sources_failed += 1
                state.consecutive_failures += 1
                state.last_http_status = res.get("http_status")
                state.error_details = res["error"]
                if state.consecutive_failures >= 3:
                    state.circuit_open_until = datetime.now(UTC) + timedelta(
                        minutes=min(30, 2 ** min(state.consecutive_failures, 5))
                    )
                errors.append({"source_id": src.id, "source_name": src.name, "error": res["error"]})
                await enqueue_webhook_events(
                    db,
                    event_type="source.failed",
                    payload={
                        "source_id": src.id,
                        "organization_id": org.id,
                        "error": res["error"],
                    },
                    dedup_key=f"source_fail:{src.id}:{run_id}",
                )
                continue

            sync_run.sources_succeeded += 1
            state.consecutive_failures = 0
            state.circuit_open_until = None
            state.error_details = None
            state.last_successful_sync_at = datetime.now(UTC)
            state.last_http_status = res.get("http_status")
            if res.get("etag"):
                state.etag = res["etag"]
            if res.get("last_modified"):
                state.last_modified = res["last_modified"]
            if res.get("next_cursor") is not None:
                state.pagination_cursor = res["next_cursor"]

            events: list[NormalizedEvent] = res["events"]
            discovered, changed, ignored = await self._persist_events(db, src, org, events)
            state.items_discovered += discovered
            state.items_changed += changed
            state.items_ignored += ignored
            sync_run.items_discovered += discovered
            sync_run.items_changed += changed
            sync_run.items_ignored += ignored

        sync_run.error_summary = errors
        if sync_run.sources_failed == 0:
            sync_run.status = "completed"
        elif sync_run.sources_succeeded > 0:
            sync_run.status = "partial_failure"
        else:
            sync_run.status = "failed"

        finished = datetime.now(UTC)
        sync_run.finished_at = finished
        started = (
            sync_run.started_at
            if sync_run.started_at.tzinfo
            else sync_run.started_at.replace(tzinfo=UTC)
        )
        sync_run.duration_ms = int((finished - started).total_seconds() * 1000)

        await db.commit()
        event_bus.publish(
            "sync.completed",
            {
                "run_id": sync_run.id,
                "status": sync_run.status,
                "items_discovered": sync_run.items_discovered,
                "items_changed": sync_run.items_changed,
            },
        )
        return sync_run

    async def _fetch_source_items(
        self,
        src: Source,
        org: Organization,
        ctx: SourceContext,
        circuit_open_until: datetime | None,
        client: httpx.AsyncClient,
    ) -> dict[str, Any]:
        t0 = time.monotonic()
        now = datetime.now(UTC)
        if circuit_open_until:
            open_until = (
                circuit_open_until
                if circuit_open_until.tzinfo
                else circuit_open_until.replace(tzinfo=UTC)
            )
            if open_until > now:
                return {
                    "source": src,
                    "org": org,
                    "events": [],
                    "error": f"Circuit open until {open_until.isoformat()}",
                    "http_status": None,
                    "duration_ms": 0.0,
                }

        try:
            connector = connector_registry.get(src.source_type)
            fetch_res = await _fetch_with_retries(connector, ctx, client)
            if fetch_res.not_modified:
                return {
                    "source": src,
                    "org": org,
                    "events": [],
                    "error": None,
                    "http_status": 304,
                    "etag": ctx.etag,
                    "last_modified": ctx.last_modified,
                    "next_cursor": ctx.pagination_cursor,
                    "duration_ms": round((time.monotonic() - t0) * 1000, 2),
                }

            normalized_events: list[NormalizedEvent] = []
            for raw in fetch_res.items:
                try:
                    normalized_events.append(connector.normalize(raw, ctx))
                except Exception as norm_exc:
                    logger.warning(f"Normalization skipped item in source {src.id}: {norm_exc}")

            return {
                "source": src,
                "org": org,
                "events": normalized_events,
                "error": None,
                "http_status": fetch_res.http_status,
                "etag": fetch_res.etag,
                "last_modified": fetch_res.last_modified,
                "next_cursor": fetch_res.next_cursor,
                "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            }
        except ConnectorError as exc:
            return {
                "source": src,
                "org": org,
                "events": [],
                "error": str(exc),
                "http_status": exc.http_status,
                "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            }
        except Exception as exc:
            return {
                "source": src,
                "org": org,
                "events": [],
                "error": f"Unexpected connector error: {exc}",
                "http_status": None,
                "duration_ms": round((time.monotonic() - t0) * 1000, 2),
            }

    async def _get_or_create_sync_state(self, db: AsyncSession, source_id: int) -> SourceSyncState:
        state = await db.get(SourceSyncState, source_id)
        if state is None:
            state = SourceSyncState(source_id=source_id)
            db.add(state)
            await db.flush()
        return state

    async def _persist_events(
        self,
        db: AsyncSession,
        src: Source,
        org: Organization,
        events: list[NormalizedEvent],
    ) -> tuple[int, int, int]:
        discovered = 0
        changed = 0
        ignored = 0

        for norm in events:
            content_hash = compute_content_hash(norm.title, norm.body, norm.source_url)
            existing = (
                await db.execute(
                    select(Event).where(
                        Event.source_id == src.id,
                        Event.external_item_id == norm.external_item_id,
                    )
                )
            ).scalar_one_or_none()

            if existing is None:
                ev = Event(
                    source_id=src.id,
                    organization_id=org.id,
                    external_item_id=norm.external_item_id,
                    event_type=norm.event_type,
                    title=norm.title,
                    body=norm.body,
                    author=norm.author,
                    source_url=norm.source_url,
                    language=norm.language,
                    content_hash=content_hash,
                    content_version=1,
                    change_status="new",
                    raw_metadata=norm.raw_metadata,
                    published_at=norm.published_at,
                    updated_at=norm.updated_at,
                )
                db.add(ev)
                await db.flush()
                db.add(
                    EventVersion(
                        event_id=ev.id,
                        version_number=1,
                        content_hash=content_hash,
                        title=norm.title,
                        body_snippet=norm.body[:500],
                        diff_summary="Initial version discovered",
                    )
                )
                await self._enrich_and_upsert_intelligence(
                    db, src, org, ev, norm, content_hash, is_new=True
                )
                discovered += 1
                changed += 1
                continue

            # Existing event: check for changes
            existing.last_seen_at = datetime.now(UTC)
            if existing.content_hash == content_hash:
                existing.raw_metadata = norm.raw_metadata
                await self._sync_upstream_opportunity_lifecycle(db, existing)
                existing.change_status = "unchanged"
                ignored += 1
                continue

            diff_summary = summarize_change(
                existing.title, norm.title, len(existing.body), len(norm.body)
            )
            existing.title = norm.title
            existing.body = norm.body
            existing.author = norm.author
            existing.source_url = norm.source_url
            existing.raw_metadata = norm.raw_metadata
            existing.updated_at = norm.updated_at or datetime.now(UTC)
            existing.content_hash = content_hash
            existing.content_version += 1
            existing.change_status = "modified"
            db.add(
                EventVersion(
                    event_id=existing.id,
                    version_number=existing.content_version,
                    content_hash=content_hash,
                    title=norm.title,
                    body_snippet=norm.body[:500],
                    diff_summary=diff_summary,
                )
            )
            await self._enrich_and_upsert_intelligence(
                db, src, org, existing, norm, content_hash, is_new=False
            )
            changed += 1

        return discovered, changed, ignored

    async def _enrich_and_upsert_intelligence(
        self,
        db: AsyncSession,
        src: Source,
        org: Organization,
        ev: Event,
        norm: NormalizedEvent,
        content_hash: str,
        *,
        is_new: bool,
    ) -> None:
        context = AIContext(
            organization_id=org.id,
            organization_name=org.name,
            organization_tags=org.tags or [],
            source_type=src.source_type,
            source_reliability=src.reliability_weight,
        )
        analysis, mode, provider = await self.intelligence_engine.assess_event(
            db,
            event_id=ev.id,
            content_hash=content_hash,
            normalized=norm,
            context=context,
        )

        comp_score, breakdown = compute_explainable_score(
            relevance=analysis.relevance_score,
            urgency=analysis.urgency,
            actionability=analysis.actionability_score,
            source_reliability=src.reliability_weight,
            confidence=analysis.confidence,
            published_at=ev.published_at,
        )

        signal = (
            await db.execute(select(Signal).where(Signal.event_id == ev.id))
        ).scalar_one_or_none()

        if signal is None:
            signal = Signal(
                event_id=ev.id,
                organization_id=org.id,
                primary_category=analysis.primary_category,
                categories=list(analysis.categories),
                urgency=analysis.urgency,
                relevance_score=analysis.relevance_score,
                confidence=analysis.confidence,
                actionability_score=analysis.actionability_score,
                composite_score=comp_score,
                score_breakdown=breakdown,
                summary_bullets=analysis.summary,
                next_action=analysis.next_action,
                required_skills=analysis.required_skills,
                deadline=analysis.deadline,
                evidence=analysis.evidence,
                reasoning_summary=analysis.reasoning_summary,
                processing_mode=mode,
                ai_provider=provider,
                published_at=ev.published_at,
            )
            db.add(signal)
            await db.flush()
            await enqueue_webhook_events(
                db,
                event_type="signal.created",
                payload={
                    "signal_id": signal.id,
                    "organization_id": org.id,
                    "urgency": signal.urgency,
                },
                dedup_key=f"sig_created:{signal.id}:{content_hash}",
            )
            event_bus.publish(
                "signal.created",
                {
                    "signal_id": signal.id,
                    "organization_id": org.id,
                    "title": ev.title,
                    "urgency": signal.urgency,
                    "primary_category": signal.primary_category,
                },
            )
            if signal.primary_category == "policy_update":
                await enqueue_webhook_events(
                    db,
                    event_type="policy.update_detected",
                    payload={"signal_id": signal.id, "organization_id": org.id, "title": ev.title},
                    dedup_key=f"policy:{signal.id}:{content_hash}",
                )
            if signal.primary_category == "maintainer_decision":
                await enqueue_webhook_events(
                    db,
                    event_type="maintainer.decision_detected",
                    payload={
                        "signal_id": signal.id,
                        "organization_id": org.id,
                        "title": ev.title,
                        "source_url": ev.source_url,
                        "next_action": signal.next_action,
                    },
                    dedup_key=f"decision:{signal.id}:{content_hash}",
                )
                event_bus.publish(
                    "maintainer.decision_detected",
                    {
                        "signal_id": signal.id,
                        "organization_id": org.id,
                        "title": ev.title,
                        "source_url": ev.source_url,
                    },
                )
        else:
            signal.primary_category = analysis.primary_category
            signal.categories = list(analysis.categories)
            signal.urgency = analysis.urgency
            signal.relevance_score = analysis.relevance_score
            signal.confidence = analysis.confidence
            signal.actionability_score = analysis.actionability_score
            signal.composite_score = comp_score
            signal.score_breakdown = breakdown
            signal.summary_bullets = analysis.summary
            signal.next_action = analysis.next_action
            signal.required_skills = analysis.required_skills
            signal.deadline = analysis.deadline
            signal.evidence = analysis.evidence
            signal.reasoning_summary = analysis.reasoning_summary
            signal.processing_mode = mode
            signal.ai_provider = provider
            await enqueue_webhook_events(
                db,
                event_type="signal.updated",
                payload={"signal_id": signal.id, "organization_id": org.id},
                dedup_key=f"sig_updated:{signal.id}:{content_hash}",
            )

        await self._upsert_repository_and_entities(db, org, ev, norm, analysis)
        await self._upsert_opportunities(db, org, ev, signal, analysis, comp_score, breakdown)
        await self._sync_upstream_opportunity_lifecycle(db, ev)

    async def _sync_upstream_opportunity_lifecycle(self, db: AsyncSession, ev: Event) -> None:
        """Auto-close opportunities when the upstream GitHub Issue or PR is closed/merged."""
        meta = ev.raw_metadata or {}
        is_closed = meta.get("state") in ("closed", "merged") or bool(meta.get("merged"))
        if not is_closed:
            return
        linked = (
            (
                await db.execute(
                    select(Opportunity).where(
                        Opportunity.source_url == ev.source_url,
                        Opportunity.status.in_(
                            ["discovered", "verified", "active", "updated", "closing_soon"]
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        now = datetime.now(UTC)
        for opp in linked:
            opp.status = "closed"
            opp.last_changed_at = now

    async def _upsert_repository_and_entities(
        self,
        db: AsyncSession,
        org: Organization,
        ev: Event,
        norm: NormalizedEvent,
        analysis: AIAnalysisResult,
    ) -> None:
        repo_name = norm.raw_metadata.get("repository")
        if repo_name and isinstance(repo_name, str) and "/" in repo_name:
            existing_repo = (
                await db.execute(select(Repository).where(Repository.full_name == repo_name))
            ).scalar_one_or_none()
            if existing_repo is None:
                db.add(
                    Repository(
                        organization_id=org.id,
                        full_name=repo_name,
                        html_url=f"https://github.com/{repo_name}",
                    )
                )

        org_entity = await self._get_or_create_entity(
            db, "organization", org.id, org.name, org.website
        )
        for ent in analysis.entities:
            target = await self._get_or_create_entity(
                db, ent.entity_type, ent.name.lower(), ent.name, None
            )
            if target.id != org_entity.id:
                db.add(
                    EntityRelationship(
                        from_entity_id=org_entity.id,
                        to_entity_id=target.id,
                        relationship_type=f"mentions_{ent.entity_type}",
                        event_id=ev.id,
                        confidence=analysis.confidence,
                    )
                )

    async def _get_or_create_entity(
        self,
        db: AsyncSession,
        entity_type: str,
        canonical_name: str,
        display_name: str,
        external_url: str | None,
    ) -> Entity:
        ent = (
            await db.execute(
                select(Entity).where(
                    Entity.entity_type == entity_type,
                    Entity.canonical_name == canonical_name[:255],
                )
            )
        ).scalar_one_or_none()
        if ent is None:
            ent = Entity(
                entity_type=entity_type,
                canonical_name=canonical_name[:255],
                display_name=display_name[:255],
                external_url=external_url,
            )
            db.add(ent)
            await db.flush()
        return ent

    async def _upsert_opportunities(
        self,
        db: AsyncSession,
        org: Organization,
        ev: Event,
        signal: Signal,
        analysis: AIAnalysisResult,
        comp_score: float,
        breakdown: dict[str, float],
    ) -> None:
        repo_name = ev.raw_metadata.get("repository")
        repo_id: int | None = None
        if repo_name:
            repo_obj = (
                await db.execute(select(Repository).where(Repository.full_name == repo_name))
            ).scalar_one_or_none()
            if repo_obj:
                repo_id = repo_obj.id

        for item in analysis.opportunities:
            existing = (
                await db.execute(
                    select(Opportunity).where(
                        Opportunity.source_url == ev.source_url,
                        Opportunity.opportunity_type == item.opportunity_type,
                    )
                )
            ).scalar_one_or_none()

            if existing is None:
                opp = Opportunity(
                    organization_id=org.id,
                    repository_id=repo_id,
                    signal_id=signal.id,
                    event_id=ev.id,
                    title=item.title,
                    description=item.description,
                    opportunity_type=item.opportunity_type,
                    source_url=ev.source_url,
                    related_ref=repo_name,
                    required_skills=item.required_skills,
                    difficulty_estimate=item.difficulty_estimate,
                    deadline=item.deadline,
                    evidence=item.evidence,
                    confidence=item.confidence,
                    composite_score=comp_score,
                    score_breakdown=breakdown,
                    recommended_action=item.recommended_action,
                    status="active" if item.confidence >= 0.65 else "discovered",
                )
                db.add(opp)
                await db.flush()
                await enqueue_webhook_events(
                    db,
                    event_type="opportunity.created",
                    payload={
                        "opportunity_id": opp.id,
                        "organization_id": org.id,
                        "title": opp.title,
                    },
                    dedup_key=f"opp_created:{opp.id}",
                )
            else:
                existing.title = item.title
                existing.description = item.description
                existing.required_skills = item.required_skills
                existing.deadline = item.deadline
                existing.confidence = item.confidence
                existing.composite_score = comp_score
                existing.score_breakdown = breakdown
                existing.recommended_action = item.recommended_action
                existing.last_confirmed_at = datetime.now(UTC)
                existing.last_changed_at = datetime.now(UTC)
                if existing.status in ("discovered", "active"):
                    existing.status = "updated"
                await enqueue_webhook_events(
                    db,
                    event_type="opportunity.updated",
                    payload={"opportunity_id": existing.id, "organization_id": org.id},
                    dedup_key=f"opp_updated:{existing.id}:{ev.content_hash}",
                )
