"""Versioned API router aggregation."""

from fastapi import APIRouter

from app.api.v1 import (
    digest,
    feedback,
    health,
    opportunities,
    organizations,
    search,
    signals,
    sources,
    stream,
    sync,
    webhooks,
)

v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(health.router)
v1_router.include_router(organizations.router)
v1_router.include_router(sources.router)
v1_router.include_router(sync.router)
v1_router.include_router(signals.router)
v1_router.include_router(opportunities.router)
v1_router.include_router(digest.router)
v1_router.include_router(search.router)
v1_router.include_router(feedback.router)
v1_router.include_router(webhooks.router)
v1_router.include_router(stream.router)
