"""Standalone background ingestion and webhook worker entrypoint.

Run separately from the API server when scaling horizontally:
    python -m app.worker
"""

import asyncio
import signal

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.ingestion.engine import IngestionService
from app.services.webhook_service import dispatch_pending_webhooks

logger = get_logger(__name__)


async def run_worker_loop() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    logger.info("OpenSource Pulse standalone worker started")
    factory = get_session_factory()
    while not stop_event.is_set():
        async with factory() as session:
            try:
                await IngestionService().run_sync(session, trigger_type="worker")
                await dispatch_pending_webhooks(session)
            except Exception as exc:
                logger.error(f"Worker cycle error: {exc}")
        try:
            await asyncio.wait_for(
                stop_event.wait(), timeout=settings.scheduler_default_interval_seconds
            )
        except TimeoutError:
            continue

    await engine.dispose()
    logger.info("OpenSource Pulse standalone worker stopped")


if __name__ == "__main__":
    asyncio.run(run_worker_loop())
