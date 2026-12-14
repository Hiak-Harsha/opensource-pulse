"""Server-Sent Events (SSE) real-time intelligence stream."""

import asyncio
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.api.deps import require_consumer_auth
from app.core.events_bus import event_bus

router = APIRouter(prefix="/stream", tags=["stream"])


@router.get("", dependencies=[Depends(require_consumer_auth)])
async def stream_events(request: Request) -> StreamingResponse:
    """Stream real-time signal, maintainer decision, and sync events via SSE."""

    async def _generator():
        q = event_bus.subscribe()
        try:
            yield 'event: connected\ndata: {"status":"listening"}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    yield f"event: {msg['event']}\ndata: {json.dumps(msg['data'], default=str)}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            event_bus.unsubscribe(q)

    return StreamingResponse(
        _generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
