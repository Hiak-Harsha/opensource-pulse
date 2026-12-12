"""User feedback endpoint for intelligence quality evaluation."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_consumer_auth
from app.db.session import get_db
from app.models.intelligence import Opportunity, Signal
from app.models.operations import UserFeedback
from app.schemas.api import FeedbackCreate, FeedbackOut

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post(
    "",
    response_model=FeedbackOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_consumer_auth)],
)
async def submit_feedback(
    payload: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
) -> FeedbackOut:
    if payload.signal_id is None and payload.opportunity_id is None:
        raise HTTPException(
            status_code=422, detail="Either signal_id or opportunity_id must be provided"
        )
    if payload.signal_id is not None and await db.get(Signal, payload.signal_id) is None:
        raise HTTPException(status_code=404, detail="Signal not found")
    if (
        payload.opportunity_id is not None
        and await db.get(Opportunity, payload.opportunity_id) is None
    ):
        raise HTTPException(status_code=404, detail="Opportunity not found")

    fb = UserFeedback(
        signal_id=payload.signal_id,
        opportunity_id=payload.opportunity_id,
        feedback_type=payload.feedback_type,
        expected_value=payload.expected_value,
        comment=payload.comment,
    )
    db.add(fb)
    await db.commit()
    await db.refresh(fb)
    return FeedbackOut(
        id=fb.id,
        signal_id=fb.signal_id,
        opportunity_id=fb.opportunity_id,
        feedback_type=fb.feedback_type,
        expected_value=fb.expected_value,
        comment=fb.comment,
        created_at=fb.created_at,
    )


@router.get("", response_model=list[FeedbackOut], dependencies=[Depends(require_consumer_auth)])
async def list_feedback(
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
) -> list[FeedbackOut]:
    rows = (
        (await db.execute(select(UserFeedback).order_by(UserFeedback.id.desc()).limit(limit)))
        .scalars()
        .all()
    )
    return [
        FeedbackOut(
            id=f.id,
            signal_id=f.signal_id,
            opportunity_id=f.opportunity_id,
            feedback_type=f.feedback_type,
            expected_value=f.expected_value,
            comment=f.comment,
            created_at=f.created_at,
        )
        for f in rows
    ]
