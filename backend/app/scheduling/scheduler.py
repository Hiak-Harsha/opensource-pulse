"""APScheduler background synchronization and webhook dispatch lifecycle."""

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import get_session_factory
from app.ingestion.engine import IngestionService, is_sync_running
from app.services.webhook_service import dispatch_pending_webhooks

logger = get_logger(__name__)

_scheduler: AsyncIOScheduler | None = None


async def _scheduled_sync_job() -> None:
    if is_sync_running():
        logger.info("Skipping scheduled sync because another sync run is active")
        return
    factory = get_session_factory()
    async with factory() as session:
        try:
            service = IngestionService()
            await service.run_sync(session, trigger_type="scheduled")
            await dispatch_pending_webhooks(session)
        except Exception as exc:
            logger.error(f"Scheduled sync job failed: {exc}")


def start_scheduler() -> None:
    global _scheduler
    settings = get_settings()
    if not settings.enable_scheduler or settings.environment == "test":
        return
    if _scheduler is not None and _scheduler.running:
        return
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _scheduled_sync_job,
        "interval",
        seconds=settings.scheduler_default_interval_seconds,
        id="pulse_periodic_sync",
        max_instances=1,
        coalesce=True,
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("Background scheduler started")


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
        logger.info("Background scheduler stopped")


def scheduler_status() -> str:
    settings = get_settings()
    if not settings.enable_scheduler or settings.environment == "test":
        return "disabled"
    if _scheduler is not None and _scheduler.running:
        return "running"
    return "stopped"
