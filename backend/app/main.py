"""FastAPI application entry point for OSS Community Sentinel."""

import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.router import v1_router
from app.api.v1.health import get_health
from app.core.config import get_settings
from app.core.logging import configure_logging, correlation_id_ctx, get_logger
from app.db.base import Base
from app.db.session import get_db, get_engine
from app.scheduling.scheduler import start_scheduler, stop_scheduler
from app.schemas.api import HealthResponse

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    start_scheduler()
    logger.info(
        "OSS Community Sentinel started", extra={"extra_data": {"env": settings.environment}}
    )
    yield
    stop_scheduler()
    await engine.dispose()
    logger.info("OSS Community Sentinel stopped")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "API-first Open Source Community Intelligence Platform: "
        "monitors legitimate public community sources, detects changes, "
        "classifies signals, and extracts actionable opportunities."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    cid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = correlation_id_ctx.set(cid)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = cid
        return response
    finally:
        correlation_id_ctx.reset(token)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled error on {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "path": request.url.path},
    )


app.include_router(v1_router)


@app.get("/api/health", response_model=HealthResponse, tags=["health"])
async def health_compat_alias(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """Compatibility alias for /api/v1/health."""
    return await get_health(db)
