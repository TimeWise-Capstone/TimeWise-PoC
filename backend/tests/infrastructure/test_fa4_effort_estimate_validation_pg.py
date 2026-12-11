"""FA4 F-09 validation cases TC-FA4-10 to 15 against PostgreSQL.

One test per Jira test case (TWTP-49 to TWTP-54). Study history is
seeded as real FA2 rows (plan, revision, blocks and session reports),
so the estimate goes through the real history reader, estimator and API.
"""

import os
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from tests.infrastructure._postgres_test_safety import (
    isolated_url_matches,
    require_isolated_database,
)
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.application.estimation.personalized import (
    REQUIRED_IMPROVEMENT,
    leave_one_out_errors,
)
from app.domain.estimation.history import build_samples
from app.infrastructure.database import create_database_engine
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan import StudyPlanRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionBlockRecord,
    StudyPlanRevisionRecord,
)
from app.infrastructure.models.study_session_report import (
    StudySessionReportRecord,
)
from app.infrastructure.repositories.effort_history_reader import (
    SqlAlchemyEffortHistoryReader,
)
from app.main import create_app


pytestmark = pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)

NOW = datetime.now(timezone.utc)
HISTORY_START = NOW - timedelta(days=120)
DUE = NOW + timedelta(days=6)

# Pattern: easy tasks finish early, hard tasks use the full plan.
DIFFICULTY_RATIOS = {1: 0.55, 2: 0.65, 3: 0.75, 4: 0.88, 5: 1.0}


class History:
    """One student with their own course, tasks and session reports."""

    def __init__(self, engine, client, setenv):
        self.engine = engine
        self._setenv = setenv
        self.student = uuid4()
        self.course = uuid4()
        self.token = f"fa4-estimate-{self.student.hex[:8]}-" + ("e" * 32)

        with Session(engine) as session, session.begin():
            session.add(StudentRecord(id=self.student))

        response = client.put(
            f"/api/v1/courses/{self.course}",
            headers=self.headers(),
            json={"code": "EST101", "name": "Estimates", "term": "Fall 2026"},
        )
        assert response.status_code == 200, response.text

    def headers(self):
        self._setenv("TIMEWISE_DEMO_TOKEN", self.token)
        self._setenv("TIMEWISE_DEMO_STUDENT_ID", str(self.student))
        return {"Authorization": f"Bearer {self.token}"}

    def _task(self, session, *, estimate, difficulty, due_at, remaining):
        task_id = uuid4()
        session.add(AcademicTaskRecord(
            id=task_id, student_id=self.student, course_id=self.course,
            source_assessment_id=None, title=f"Task {task_id.hex[:6]}",
            due_at=due_at, weight_percent=Decimal("20.00"),
            estimated_effort_minutes=estimate,
            remaining_effort_minutes=remaining, difficulty=difficulty,
        ))
        session.flush()
        return task_id

    def new_task(self, estimate, difficulty=3):
        with Session(self.engine) as session, session.begin():
            return self._task(
                session, estimate=estimate, difficulty=difficulty,
                due_at=DUE, remaining=estimate,
            )

    def add_sessions(self, sessions):
        """sessions: (difficulty, planned, completed). One past task and
        one reported block each, studied 3 days before the deadline."""

        plan_id, revision_id = uuid4(), uuid4()

        with Session(self.engine) as session, session.begin():
            session.add(StudyPlanRecord(id=plan_id, student_id=self.student))
            session.flush()
            session.add(StudyPlanRevisionRecord(
                id=revision_id, plan_id=plan_id, student_id=self.student,
                revision_number=1, recorded_at=HISTORY_START,
            ))
            session.flush()

            for index, (difficulty, planned, completed) in enumerate(sessions):
                start = HISTORY_START + timedelta(days=index, hours=14)
                end = start + timedelta(minutes=planned)
                task_id = self._task(
                    session, estimate=planned, difficulty=difficulty,
                    due_at=start + timedelta(days=3), remaining=0,
                )
                block_id = uuid4()
                session.add(StudyPlanRevisionBlockRecord(
                    revision_id=revision_id, block_id=block_id,
                    student_id=self.student, task_id=task_id,
                    start_at=start, end_at=end,
                ))
                session.flush()

                if completed == 0:
                    outcome = "missed"
                elif completed == planned:
                    outcome = "completed"
                else:
                    outcome = "partially_completed"

                session.add(StudySessionReportRecord(
                    revision_id=revision_id, block_id=block_id,
                    outcome=outcome, planned_minutes=planned,
                    completed_minutes=completed,
                    reported_at=end, recorded_at=end,
                ))

    def loo_errors(self, exclude):
        with Session(self.engine) as session:
            rows = SqlAlchemyEffortHistoryReader(session).list_session_rows(
                self.student, exclude,
            )

        return leave_one_out_errors(build_samples(rows))

    def row_counts(self):
        with Session(self.engine) as session:
            revisions = select(StudyPlanRevisionRecord.id).where(
                StudyPlanRevisionRecord.student_id == self.student
            )

            def count(model, condition):
                return session.scalar(
                    select(func.count()).select_from(model).where(condition)
                )

            return (
                count(AcademicTaskRecord,
                      AcademicTaskRecord.student_id == self.student),
                count(StudyPlanRevisionRecord,
                      StudyPlanRevisionRecord.student_id == self.student),
                count(StudyPlanRevisionBlockRecord,
                      StudyPlanRevisionBlockRecord.student_id == self.student),
                count(StudySessionReportRecord,
                      StudySessionReportRecord.revision_id.in_(revisions)),
            )

    def task_row(self, task_id):
        with Session(self.engine) as session:
            record = session.get(AcademicTaskRecord, task_id)
            return (
                record.title, record.due_at, record.weight_percent,
                record.estimated_effort_minutes,
                record.remaining_effort_minutes, record.difficulty,
            )

    def delete(self):
        with Session(self.engine) as session, session.begin():
            revisions = select(StudyPlanRevisionRecord.id).where(
                StudyPlanRevisionRecord.student_id == self.student
            )
            session.execute(delete(StudySessionReportRecord).where(
                StudySessionReportRecord.revision_id.in_(revisions)
            ))
            session.execute(delete(StudyPlanRevisionBlockRecord).where(
                StudyPlanRevisionBlockRecord.student_id == self.student
            ))

            for model in (
                StudyPlanRevisionRecord,
                StudyPlanRecord,
                AcademicTaskRecord,
                CourseRecord,
            ):
                session.execute(
                    delete(model).where(model.student_id == self.student)
                )

            session.execute(
                delete(StudentRecord).where(StudentRecord.id == self.student)
            )


@pytest.fixture
def api(monkeypatch):
    engine = create_database_engine()

    # Never run this integration test against a remote database.
    if (
        engine.url.drivername != "postgresql+psycopg"
        or engine.url.host != "127.0.0.1"
        or not isolated_url_matches(engine.url, "general")
    ):
        engine.dispose()
        pytest.fail("Expected an explicit isolated PostgreSQL test database.")

    require_isolated_database(engine, "general")

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_RESOURCE_RANKING", "keyword")

    created = []

    with TestClient(create_app()) as client:
        def student():
            history = History(engine, client, monkeypatch.setenv)
            created.append(history)
            return history

        try:
            yield client, student
        finally:
            for history in created:
                history.delete()

            engine.dispose()


def _estimate(client, task_id, headers):
    return client.get(
        f"/api/v1/effort-estimates/tasks/{task_id}", headers=headers,
    )


def test_tc_fa4_10_short_history_returns_own_estimate(api):
    client, student = api
    history = student()
    # 2 usable tasks, plus one whose only session was missed.
    history.add_sessions([(3, 100, 70), (3, 100, 60), (3, 100, 0)])
    task = history.new_task(120)

    response = _estimate(client, task, history.headers())
    body = response.json()

    assert response.status_code == 200, response.text
    assert body["student_estimate_minutes"] == 120
    assert body["suggested_minutes"] == 120
    assert body["has_enough_history"] is False
    assert body["source"] == "student_estimate"
    assert body["history_size"] == 2
    assert body["reason"]


def test_tc_fa4_11_history_adjusts_the_estimate(api):
    client, student = api
    history = student()
    history.add_sessions([(3, 100, 55)] * 6)
    task = history.new_task(120)

    response = _estimate(client, task, history.headers())
    body = response.json()

    # (6 x 0.55 + 3 x 1.0) / 9 = 0.70; 120 x 0.70 = 84, rounded to 85.
    assert response.status_code == 200, response.text
    assert body["student_estimate_minutes"] == 120
    assert body["suggested_minutes"] == 85
    assert body["source"] == "baseline"
    assert body["history_size"] == 6
    assert body["has_enough_history"] is True
    assert "70%" in body["reason"]


def test_tc_fa4_12_other_or_missing_task_returns_404(api):
    client, student = api
    owner = student()
    owner.add_sessions([(3, 100, 55)] * 6)
    task = owner.new_task(120)
    other = student()

    other_student = _estimate(client, task, other.headers())
    missing = _estimate(client, uuid4(), owner.headers())

    # Same body for both, so the other student can't tell the task exists.
    assert other_student.status_code == 404
    assert missing.status_code == 404
    assert other_student.json() == missing.json()
    assert "suggested_minutes" not in other_student.text


def test_tc_fa4_13_missing_or_invalid_token_returns_401(api):
    client, student = api
    history = student()
    task = history.new_task(120)

    no_token = client.get(f"/api/v1/effort-estimates/tasks/{task}")
    bad_token = _estimate(client, task, {
        "Authorization": "Bearer not-the-configured-token-" + ("x" * 24),
    })

    assert no_token.status_code == 401
    assert bad_token.status_code == 401
    assert "suggested_minutes" not in no_token.text
    assert "suggested_minutes" not in bad_token.text


def test_tc_fa4_14_saved_task_is_not_changed(api):
    client, student = api
    history = student()
    history.add_sessions([(3, 100, 55)] * 6)
    task = history.new_task(120)
    task_before = history.task_row(task)
    counts_before = history.row_counts()

    for _ in range(4):
        response = _estimate(client, task, history.headers())
        assert response.status_code == 200
        assert response.json()["suggested_minutes"] == 85

    # The suggestion is never written back to the task.
    assert history.task_row(task) == task_before
    assert task_before[3:5] == (120, 120)
    assert history.row_counts() == counts_before


def test_tc_fa4_15_model_used_only_when_it_beats_baseline(api):
    client, student = api

    patterned = student()
    patterned.add_sessions([
        (n % 5 + 1, 200, round(200 * DIFFICULTY_RATIOS[n % 5 + 1]))
        for n in range(20)
    ])
    easy = patterned.new_task(200, difficulty=1)
    hard = patterned.new_task(200, difficulty=5)

    rng = random.Random(0)
    noisy = student()
    noisy.add_sessions([
        (rng.randint(1, 5), 200, round(200 * rng.uniform(0.5, 1.0)))
        for _ in range(12)
    ])
    noisy_task = noisy.new_task(200, difficulty=5)

    baseline_error, ridge_error = patterned.loo_errors(easy)
    assert ridge_error < baseline_error * (1 - REQUIRED_IMPROVEMENT)

    easy_body = _estimate(client, easy, patterned.headers()).json()
    hard_body = _estimate(client, hard, patterned.headers()).json()

    assert easy_body["source"] == "personal_model"
    assert hard_body["source"] == "personal_model"
    assert easy_body["history_size"] == 20
    assert easy_body["suggested_minutes"] < hard_body["suggested_minutes"]

    baseline_error, ridge_error = noisy.loo_errors(noisy_task)
    assert ridge_error >= baseline_error * (1 - REQUIRED_IMPROVEMENT)

    noisy_body = _estimate(client, noisy_task, noisy.headers()).json()

    assert noisy_body["source"] == "baseline"
    assert noisy_body["history_size"] == 12
