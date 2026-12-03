"""FA3 reminder preferences endpoints.

These endpoints expose and update a single per-student row in the
``reminder_preferences`` table. Reminder delivery is a separate
concern; nothing here sends a reminder.
"""

from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.infrastructure.models.reminder_preference import (
    ReminderPreferenceRecord,
)


router = APIRouter(
    prefix="/api/v1/analytics",
    tags=["FA3 Analytics"],
)


DEFAULT_LEAD_TIME_MINUTES = 15


class ReminderPreferencesPayload(BaseModel):
    lead_time_minutes: int = Field(ge=0, le=1440)
    in_app_enabled: bool
    email_summary_enabled: bool
    push_enabled: bool


def get_db_session(request: Request) -> Iterator[Session]:
    try:
        engine = request.app.state.database_engine_manager.get_engine()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is not configured.",
        ) from exc
    with Session(engine) as session:
        yield session


@router.get("/reminder-preferences", response_model=ReminderPreferencesPayload)
def get_reminder_preferences(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> ReminderPreferencesPayload:
    record = session.scalar(
        select(ReminderPreferenceRecord).where(
            ReminderPreferenceRecord.student_id == student_id
        )
    )
    if record is None:
        return ReminderPreferencesPayload(
            lead_time_minutes=DEFAULT_LEAD_TIME_MINUTES,
            in_app_enabled=True,
            email_summary_enabled=False,
            push_enabled=False,
        )
    return ReminderPreferencesPayload(
        lead_time_minutes=record.lead_time_minutes,
        in_app_enabled=record.in_app_enabled,
        email_summary_enabled=record.email_summary_enabled,
        push_enabled=record.push_enabled,
    )


@router.put("/reminder-preferences", response_model=ReminderPreferencesPayload)
def save_reminder_preferences(
    payload: ReminderPreferencesPayload,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> ReminderPreferencesPayload:
    with session.begin():
        record = session.scalar(
            select(ReminderPreferenceRecord)
            .where(ReminderPreferenceRecord.student_id == student_id)
            .with_for_update()
        )
        if record is None:
            record = ReminderPreferenceRecord(student_id=student_id)
            session.add(record)
        record.lead_time_minutes = payload.lead_time_minutes
        record.in_app_enabled = payload.in_app_enabled
        record.email_summary_enabled = payload.email_summary_enabled
        record.push_enabled = payload.push_enabled
    return payload
