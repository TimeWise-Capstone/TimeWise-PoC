"""FA3 analytics endpoints: adherence, streaks, actual vs planned.

All figures are derived from already-persisted FA2 data (academic
tasks and generated study plans). No new write path is introduced.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.study_block import StudyBlockRecord
from app.infrastructure.models.study_plan import StudyPlanRecord


router = APIRouter(
    prefix="/api/v1/analytics",
    tags=["FA3 Analytics"],
)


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


@dataclass(frozen=True)
class StudyTaskSnapshot:
    task_id: UUID
    estimated_effort_minutes: int
    remaining_effort_minutes: int
    due_at: datetime


def load_task_snapshots(
    session: Session, student_id: UUID
) -> list[StudyTaskSnapshot]:
    """Read the student's current FA2 task effort state."""
    rows = session.scalars(
        select(AcademicTaskRecord).where(
            AcademicTaskRecord.student_id == student_id
        )
    ).all()
    return [
        StudyTaskSnapshot(
            task_id=row.id,
            estimated_effort_minutes=int(row.estimated_effort_minutes),
            remaining_effort_minutes=int(row.remaining_effort_minutes),
            due_at=row.due_at,
        )
        for row in rows
    ]


def consumed_minutes(snapshot: StudyTaskSnapshot) -> int:
    """Effort already reconciled by FA2 (estimated minus remaining)."""
    diff = snapshot.estimated_effort_minutes - snapshot.remaining_effort_minutes
    return diff if diff > 0 else 0


class AnalyticsAvailabilityResponse(BaseModel):
    has_persistent_tasks: bool
    has_latest_plan: bool


class StudyTimeSummaryResponse(BaseModel):
    planned_total_minutes: int
    actual_total_minutes: int
    remaining_total_minutes: int
    on_track: bool


@router.get("/study-time-summary", response_model=StudyTimeSummaryResponse)
def get_study_time_summary(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StudyTimeSummaryResponse:
    """Actual study time (FA2-reconciled) versus original estimates."""
    tasks = load_task_snapshots(session, student_id)
    planned = sum(t.estimated_effort_minutes for t in tasks)
    remaining = sum(t.remaining_effort_minutes for t in tasks)
    actual = sum(consumed_minutes(t) for t in tasks)

    now = datetime.now(timezone.utc)
    future_tasks = [t for t in tasks if t.due_at > now]
    on_track = all(
        t.remaining_effort_minutes <= t.estimated_effort_minutes
        for t in future_tasks
    )

    return StudyTimeSummaryResponse(
        planned_total_minutes=planned,
        actual_total_minutes=actual,
        remaining_total_minutes=remaining,
        on_track=on_track,
    )


class PlanAdherenceResponse(BaseModel):
    scheduled_minutes: int
    consumed_minutes: int
    adherence_ratio: float
    completed_tasks: int
    total_tasks: int


class StudyStreakResponse(BaseModel):
    current_day_streak: int
    longest_day_streak: int
    streak_window_days: int


@router.get("/plan-adherence", response_model=PlanAdherenceResponse)
def get_plan_adherence(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> PlanAdherenceResponse:
    """How much of the scheduled workload FA2 has reconciled as consumed."""
    tasks = load_task_snapshots(session, student_id)
    total_tasks = len(tasks)
    completed_tasks = sum(1 for t in tasks if t.remaining_effort_minutes == 0)
    consumed = sum(consumed_minutes(t) for t in tasks)

    scheduled_rows = session.execute(
        select(StudyBlockRecord.start_at, StudyBlockRecord.end_at).where(
            StudyBlockRecord.student_id == student_id
        )
    ).all()
    scheduled = 0
    for start_at, end_at in scheduled_rows:
        scheduled += int((end_at - start_at).total_seconds() // 60)

    ratio = 0.0 if scheduled == 0 else min(1.0, consumed / scheduled)

    return PlanAdherenceResponse(
        scheduled_minutes=scheduled,
        consumed_minutes=consumed,
        adherence_ratio=round(ratio, 4),
        completed_tasks=completed_tasks,
        total_tasks=total_tasks,
    )


class RecoveryNoticeResponse(BaseModel):
    plan_generated_at: datetime | None
    has_reconciled_effort: bool
    plan_is_stale: bool


@router.get("/recovery-notice", response_model=RecoveryNoticeResponse)
def get_recovery_notice(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> RecoveryNoticeResponse:
    """Flag when the latest plan predates any FA2 remaining-effort reconciliation."""
    plan = session.scalar(
        select(StudyPlanRecord)
        .where(StudyPlanRecord.student_id == student_id)
        .order_by(StudyPlanRecord.last_generated_at.desc())
        .limit(1)
    )
    tasks = load_task_snapshots(session, student_id)
    has_reconciled = any(consumed_minutes(t) > 0 for t in tasks)
    is_stale = bool(plan and has_reconciled)
    return RecoveryNoticeResponse(
        plan_generated_at=plan.last_generated_at if plan else None,
        has_reconciled_effort=has_reconciled,
        plan_is_stale=is_stale,
    )


HEATMAP_WINDOW_DAYS = 14


class HeatmapDayPoint(BaseModel):
    day: date
    scheduled_minutes: int
    actual_minutes: int


class ActivityHeatmapResponse(BaseModel):
    window_days: int
    days: list[HeatmapDayPoint]


@router.get("/activity-heatmap", response_model=ActivityHeatmapResponse)
def get_activity_heatmap(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> ActivityHeatmapResponse:
    """Per-day scheduled minutes and actual (reconciled) consumption."""
    today = datetime.now(timezone.utc).date()
    window_start = today - timedelta(days=HEATMAP_WINDOW_DAYS - 1)
    window_start_dt = datetime.combine(
        window_start, datetime.min.time(), tzinfo=timezone.utc
    )

    scheduled_rows = session.execute(
        select(
            StudyBlockRecord.start_at,
            StudyBlockRecord.end_at,
        ).where(
            StudyBlockRecord.student_id == student_id,
            StudyBlockRecord.end_at > window_start_dt,
        )
    ).all()

    now_utc = datetime.now(timezone.utc)
    scheduled_by_day: dict[date, int] = {}
    actual_by_day: dict[date, int] = {}
    for start_at, end_at in scheduled_rows:
        if end_at.tzinfo is None:
            end_at = end_at.replace(tzinfo=timezone.utc)
        if start_at.tzinfo is None:
            start_at = start_at.replace(tzinfo=timezone.utc)
        day = start_at.date()
        minutes = int((end_at - start_at).total_seconds() // 60)
        scheduled_by_day[day] = scheduled_by_day.get(day, 0) + minutes
        if end_at <= now_utc:
            actual_by_day[day] = actual_by_day.get(day, 0) + minutes

    days = []
    for offset in range(HEATMAP_WINDOW_DAYS):
        day = window_start + timedelta(days=offset)
        days.append(
            HeatmapDayPoint(
                day=day,
                scheduled_minutes=scheduled_by_day.get(day, 0),
                actual_minutes=actual_by_day.get(day, 0),
            )
        )

    return ActivityHeatmapResponse(
        window_days=HEATMAP_WINDOW_DAYS,
        days=days,
    )


STREAK_WINDOW_DAYS = 30


@router.get("/study-streak", response_model=StudyStreakResponse)
def get_study_streak(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> StudyStreakResponse:
    """Days (in the window) with at least one scheduled study block."""
    today = datetime.now(timezone.utc).date()
    window_start = today - timedelta(days=STREAK_WINDOW_DAYS - 1)

    rows = session.execute(
        select(StudyBlockRecord.start_at).where(
            StudyBlockRecord.student_id == student_id,
            StudyBlockRecord.start_at >= datetime.combine(
                window_start, datetime.min.time(), tzinfo=timezone.utc
            ),
        )
    ).all()
    active_days: set[date] = {row[0].date() for row in rows}

    longest = 0
    current = 0
    for offset in range(STREAK_WINDOW_DAYS):
        day = window_start + timedelta(days=offset)
        if day in active_days:
            current += 1
            longest = max(longest, current)
        else:
            current = 0

    return StudyStreakResponse(
        current_day_streak=current,
        longest_day_streak=longest,
        streak_window_days=STREAK_WINDOW_DAYS,
    )


@router.get("/availability", response_model=AnalyticsAvailabilityResponse)
def get_analytics_availability(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> AnalyticsAvailabilityResponse:
    """Advertise which analytics views can be filled in for this student."""
    has_tasks = session.scalar(
        select(AcademicTaskRecord.id)
        .where(AcademicTaskRecord.student_id == student_id)
        .limit(1)
    ) is not None
    has_plan = session.scalar(
        select(StudyPlanRecord.id)
        .where(StudyPlanRecord.student_id == student_id)
        .limit(1)
    ) is not None
    return AnalyticsAvailabilityResponse(
        has_persistent_tasks=has_tasks,
        has_latest_plan=has_plan,
    )
