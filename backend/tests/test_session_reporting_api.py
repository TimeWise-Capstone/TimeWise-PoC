"""Authenticated HTTP integration tests for historical FA2 session reports.

Uses only a disposable in-memory SQLite database. The real development
database is never accessed. PostgreSQL locking was tested separately.
"""

from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1.persistent_planning import get_db_session
from app.main import create_app
from app.infrastructure.models import assessment  # noqa: F401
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
from app.infrastructure.orm_base import Base


TOKEN = "test-only-session-report-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def at(hour):
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


def payload(outcome="completed", completed=60):
    return {
        "outcome": outcome,
        "completed_minutes": completed,
        "reported_at": "2026-11-24T15:00:00Z",
    }


def report_url(ids, revision="revision_1", block=None):
    return (
        f"/api/v1/planning/revisions/{ids[revision]}"
        f"/blocks/{block or ids['shared_block']}/report"
    )


def list_url(ids, revision="revision_1"):
    return (
        f"/api/v1/planning/revisions/{ids[revision]}/reports"
    )


def report_count(engine):
    with Session(engine) as session:
        return session.scalar(
            select(func.count()).select_from(
                StudySessionReportRecord
            )
        )


def planning_state(engine):
    """Capture existing plans and immutable history without report rows."""

    with Session(engine) as session:
        plans = tuple(sorted(
            (
                str(item.id),
                str(item.student_id),
                item.result_snapshot,
                item.last_generated_at,
            )
            for item in session.scalars(
                select(StudyPlanRecord)
            ).all()
        ))

        revisions = tuple(sorted(
            (
                str(item.id),
                str(item.plan_id),
                item.revision_number,
                item.result_snapshot,
                item.generated_at,
            )
            for item in session.scalars(
                select(StudyPlanRevisionRecord)
            ).all()
        ))

        blocks = tuple(sorted(
            (
                str(item.revision_id),
                str(item.block_id),
                str(item.student_id),
                str(item.task_id),
                item.start_at,
                item.end_at,
            )
            for item in session.scalars(
                select(StudyPlanRevisionBlockRecord)
            ).all()
        ))

    return plans, revisions, blocks


@pytest.fixture
def api(monkeypatch):
    """Exercise the registered application router and real local-demo auth."""

    ids = {
        key: uuid4()
        for key in (
            "owner",
            "other",
            "owner_course",
            "other_course",
            "owner_task",
            "other_task",
            "owner_plan",
            "other_plan",
            "revision_1",
            "revision_2",
            "other_revision",
            "shared_block",
        )
    }

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID", str(ids["owner"])
    )

    # A single shared connection makes the in-memory SQLite database
    # visible to TestClient's request-handling threads.
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection, _):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()

    try:
        Base.metadata.create_all(engine)

        with Session(engine) as session:
            session.add_all([
                StudentRecord(id=ids["owner"]),
                StudentRecord(id=ids["other"]),
            ])
            session.flush()

            for who in ("owner", "other"):
                session.add(
                    CourseRecord(
                        id=ids[f"{who}_course"],
                        student_id=ids[who],
                        code=f"M93{who[0].upper()}",
                        name="HTTP Session Reporting",
                        term="Test",
                    )
                )

            session.flush()

            for who in ("owner", "other"):
                session.add(
                    AcademicTaskRecord(
                        id=ids[f"{who}_task"],
                        student_id=ids[who],
                        course_id=ids[f"{who}_course"],
                        source_assessment_id=None,
                        title="Historical study work",
                        due_at=at(22),
                        weight_percent=Decimal("30"),
                        estimated_effort_minutes=120,
                        remaining_effort_minutes=120,
                        difficulty=3,
                    )
                )

                session.add(
                    StudyPlanRecord(
                        id=ids[f"{who}_plan"],
                        student_id=ids[who],
                        result_snapshot={"preserve": who},
                        last_generated_at=at(9),
                    )
                )

            session.flush()

            for who, key, number in (
                ("owner", "revision_1", 1),
                ("owner", "revision_2", 2),
                ("other", "other_revision", 1),
            ):
                session.add(
                    StudyPlanRevisionRecord(
                        id=ids[key],
                        plan_id=ids[f"{who}_plan"],
                        student_id=ids[who],
                        revision_number=number,
                        result_snapshot={"revision": number},
                        generated_at=at(9),
                        recorded_at=at(9),
                    )
                )
                session.flush()

                # Reusing the same block UUID tests revision isolation.
                session.add(
                    StudyPlanRevisionBlockRecord(
                        revision_id=ids[key],
                        block_id=ids["shared_block"],
                        student_id=ids[who],
                        task_id=ids[f"{who}_task"],
                        start_at=at(11),
                        end_at=at(12),
                    )
                )

            session.commit()

        application = create_app()

        def isolated_session():
            with Session(engine) as session:
                yield session

        application.dependency_overrides[
            get_db_session
        ] = isolated_session

        with TestClient(application) as client:
            yield client, ids, engine

        application.dependency_overrides.clear()

    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("method", "path_kind"),
    [
        ("PUT", "report"),
        ("GET", "report"),
        ("GET", "list"),
    ],
)
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer invalid-token"}],
)
def test_all_routes_require_valid_bearer_auth(
    api, method, path_kind, headers
):
    client, ids, engine = api

    url = (
        report_url(ids)
        if path_kind == "report"
        else list_url(ids)
    )

    response = client.request(
        method,
        url,
        headers=headers,
        json=payload() if method == "PUT" else None,
    )

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert report_count(engine) == 0


def test_owned_revision_without_reports_is_empty_not_missed(api):
    client, ids, engine = api

    single = client.get(report_url(ids), headers=HEADERS)
    listing = client.get(list_url(ids), headers=HEADERS)

    assert single.status_code == 404
    assert listing.status_code == 200
    assert listing.json() == {
        "revision_id": str(ids["revision_1"]),
        "reports": [],
    }
    assert report_count(engine) == 0


def test_put_get_and_list_real_persisted_partial_report(api):
    client, ids, engine = api

    submitted = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload("partially_completed", 25),
    )

    assert submitted.status_code == 200, submitted.text

    body = submitted.json()

    assert body["revision_id"] == str(ids["revision_1"])
    assert body["plan_id"] == str(ids["owner_plan"])
    assert body["block_id"] == str(ids["shared_block"])
    assert body["outcome"] == "partially_completed"
    assert body["planned_minutes"] == 60
    assert body["completed_minutes"] == 25
    assert body["unfinished_minutes"] == 35
    assert "student_id" not in body

    retrieved = client.get(
        report_url(ids),
        headers=HEADERS,
    )
    listing = client.get(
        list_url(ids),
        headers=HEADERS,
    )

    assert retrieved.status_code == 200
    assert retrieved.json() == body

    assert listing.status_code == 200
    assert listing.json()["reports"] == [body]
    assert report_count(engine) == 1


def test_identical_put_is_idempotent(api):
    client, ids, engine = api

    first = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload(),
    )

    assert first.status_code == 200

    with Session(engine) as session:
        recorded_before = session.get(
            StudySessionReportRecord,
            (ids["revision_1"], ids["shared_block"]),
        ).recorded_at

    repeated = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload(),
    )

    assert repeated.status_code == 200
    assert repeated.json() == first.json()

    with Session(engine) as session:
        recorded_after = session.get(
            StudySessionReportRecord,
            (ids["revision_1"], ids["shared_block"]),
        ).recorded_at

    assert recorded_after == recorded_before
    assert report_count(engine) == 1


def test_conflicting_put_returns_409_without_overwrite(api):
    client, ids, engine = api

    before = planning_state(engine)

    first = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload(),
    )
    assert first.status_code == 200

    conflicting = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload("missed", 0),
    )

    assert conflicting.status_code == 409

    stored = client.get(
        report_url(ids),
        headers=HEADERS,
    )

    assert stored.status_code == 200
    assert stored.json() == first.json()
    assert report_count(engine) == 1
    assert planning_state(engine) == before


@pytest.mark.parametrize(
    "invalid_body",
    [
        {"outcome": "skipped"},
        {"completed_minutes": -1},
        {"completed_minutes": "25"},
        {"completed_minutes": True},
        {"reported_at": "2026-11-24T15:00:00"},
        {"student_id": "not-allowed"},
        {"planned_minutes": 60},
        {"outcome": "completed", "completed_minutes": 59},
        {"outcome": "missed", "completed_minutes": 10},
        {"outcome": "partially_completed", "completed_minutes": 0},
        {"outcome": "partially_completed", "completed_minutes": 60},
    ],
)
def test_invalid_report_returns_422_without_persistence(
    api, invalid_body
):
    client, ids, engine = api

    invalid = payload()
    invalid.update(invalid_body)

    response = client.put(
        report_url(ids),
        headers=HEADERS,
        json=invalid,
    )

    assert response.status_code == 422, response.text
    assert report_count(engine) == 0


def test_invalid_uuid_path_returns_422(api):
    client, ids, engine = api

    url = (
        "/api/v1/planning/revisions/not-a-uuid"
        f"/blocks/{ids['shared_block']}/report"
    )

    response = client.put(
        url, headers=HEADERS, json=payload()
    )

    assert response.status_code == 422
    assert report_count(engine) == 0


def test_unknown_historical_revision_is_not_found(api):
    client, ids, engine = api

    unknown = uuid4()

    url = (
        f"/api/v1/planning/revisions/{unknown}"
        f"/blocks/{ids['shared_block']}/report"
    )

    assert client.put(
        url, headers=HEADERS, json=payload()
    ).status_code == 404

    assert client.get(
        url, headers=HEADERS
    ).status_code == 404

    assert client.get(
        f"/api/v1/planning/revisions/{unknown}/reports",
        headers=HEADERS,
    ).status_code == 404

    assert report_count(engine) == 0


def test_foreign_student_cannot_access_owned_revision(
    api, monkeypatch
):
    client, ids, engine = api

    # The same valid token is now mapped to the second test student.
    # The endpoint must use authenticated identity, not client input.
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(ids["other"]),
    )

    assert client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload(),
    ).status_code == 404

    assert client.get(
        report_url(ids),
        headers=HEADERS,
    ).status_code == 404

    assert client.get(
        list_url(ids),
        headers=HEADERS,
    ).status_code == 404

    assert report_count(engine) == 0


def test_different_student_can_report_own_revision(
    api, monkeypatch
):
    client, ids, engine = api

    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(ids["other"]),
    )

    response = client.put(
        report_url(ids, revision="other_revision"),
        headers=HEADERS,
        json=payload("missed", 0),
    )

    assert response.status_code == 200, response.text
    assert response.json()["plan_id"] == str(ids["other_plan"])
    assert response.json()["outcome"] == "missed"
    assert response.json()["unfinished_minutes"] == 60

    # Returning to the original student must not expose the report.
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(ids["owner"]),
    )

    hidden = client.get(
        report_url(ids, revision="other_revision"),
        headers=HEADERS,
    )

    assert hidden.status_code == 404
    assert report_count(engine) == 1


def test_same_block_id_in_different_revisions_is_independent(api):
    client, ids, engine = api

    first = client.put(
        report_url(ids, revision="revision_1"),
        headers=HEADERS,
        json=payload("completed", 60),
    )

    second = client.put(
        report_url(ids, revision="revision_2"),
        headers=HEADERS,
        json=payload("partially_completed", 25),
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert report_count(engine) == 2

    assert client.get(
        report_url(ids, revision="revision_1"),
        headers=HEADERS,
    ).json()["completed_minutes"] == 60

    assert client.get(
        report_url(ids, revision="revision_2"),
        headers=HEADERS,
    ).json()["completed_minutes"] == 25


def test_reporting_missed_session_does_not_regenerate_plan(api):
    client, ids, engine = api

    before = planning_state(engine)

    response = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload("missed", 0),
    )

    assert response.status_code == 200, response.text
    assert response.json()["unfinished_minutes"] == 60

    assert planning_state(engine) == before
    assert report_count(engine) == 1


@contextmanager
def capture_reporting_selects(engine):
    """Capture real SELECT execution and compile PostgreSQL SQL."""

    queries = []

    def capture(
        connection,
        cursor,
        statement,
        parameters,
        context,
        executemany,
    ):
        compiled = context.compiled

        if compiled is None:
            return

        expression = compiled.statement

        if not getattr(expression, "is_select", False):
            return

        pg_statement = expression.compile(
            dialect=postgresql.dialect()
        )

        sql = " ".join(str(pg_statement).split())

        # Use parameters for this execution, not potentially cached
        # parameter values from an earlier compiled SQL statement.
        executed_params = tuple(
            context.compiled_parameters[0].values()
        )

        queries.append((sql, executed_params))

    event.listen(
        engine,
        "before_cursor_execute",
        capture,
    )

    try:
        yield queries

    finally:
        event.remove(
            engine,
            "before_cursor_execute",
            capture,
        )


def test_report_submission_locks_student_before_historical_block(api):
    client, ids, engine = api

    before = planning_state(engine)

    with capture_reporting_selects(engine) as queries:
        response = client.put(
            report_url(ids),
            headers=HEADERS,
            json=payload("partially_completed", 25),
        )

    assert response.status_code == 200, response.text
    assert response.json()["completed_minutes"] == 25

    assert len(queries) >= 2

    student_sql, student_params = queries[0]
    block_sql, block_params = queries[1]

    assert student_sql.startswith("SELECT students.id")
    assert "FROM students" in student_sql
    assert "WHERE students.id =" in student_sql
    assert student_sql.endswith("FOR UPDATE")
    assert student_params == (ids["owner"],)

    assert "FROM study_plan_revision_blocks" in block_sql

    assert block_sql.endswith(
        "FOR UPDATE OF study_plan_revision_blocks"
    )

    assert {
        ids["owner"],
        ids["revision_1"],
        ids["shared_block"],
    }.issubset(set(block_params))

    lock_queries = [
        sql
        for sql, _ in queries
        if "FOR UPDATE" in sql
    ]

    assert lock_queries == [
        student_sql,
        block_sql,
    ]

    assert report_count(engine) == 1
    assert planning_state(engine) == before


def test_missing_student_rejected_before_historical_report_access(
    api, monkeypatch
):
    client, ids, engine = api

    missing_student = uuid4()

    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(missing_student),
    )

    before = planning_state(engine)

    with capture_reporting_selects(engine) as queries:
        response = client.put(
            report_url(ids),
            headers=HEADERS,
            json=payload(),
        )

    assert response.status_code == 404

    assert response.json()["detail"] == (
        "Historical study block not found."
    )

    # No historical block or report query should execute
    # after the authenticated student fails the lock check.
    assert len(queries) == 1

    sql, parameters = queries[0]

    assert sql.startswith("SELECT students.id")
    assert sql.endswith("FOR UPDATE")
    assert parameters == (missing_student,)

    assert report_count(engine) == 0
    assert planning_state(engine) == before


def test_report_reads_do_not_acquire_write_locks(api):
    client, ids, engine = api

    submitted = client.put(
        report_url(ids),
        headers=HEADERS,
        json=payload("partially_completed", 25),
    )

    assert submitted.status_code == 200, submitted.text

    before = planning_state(engine)

    with capture_reporting_selects(engine) as queries:
        single = client.get(
            report_url(ids),
            headers=HEADERS,
        )

        listing = client.get(
            list_url(ids),
            headers=HEADERS,
        )

    assert single.status_code == 200, single.text
    assert listing.status_code == 200, listing.text

    assert single.json() == submitted.json()

    assert listing.json()["reports"] == [
        submitted.json()
    ]

    assert queries

    assert all(
        "FOR UPDATE" not in sql
        for sql, _ in queries
    )

    assert report_count(engine) == 1
    assert planning_state(engine) == before



# TIM-312: Temporal eligibility for new historical session reports.
@pytest.mark.parametrize(
    (
        "end_hour",
        "reported_at",
        "outcome",
        "completed",
        "expected_status",
    ),
    [
        (16, "2026-11-24T15:00:00Z", "completed", 60, 422),
        (12, "2026-11-24T11:59:59Z", "partially_completed", 25, 422),
        (12, "2026-11-24T15:00:01Z", "completed", 60, 422),
        (16, "2026-11-24T16:00:00Z", "missed", 0, 422),
        (12, "2026-11-24T12:00:00Z", "completed", 60, 200),
        (12, "2026-11-24T15:00:00Z", "partially_completed", 25, 200),
        (12, "2026-11-24T07:00:00-05:00", "missed", 0, 200),
    ],
    ids=[
        "block-not-ended",
        "report-before-block-end",
        "future-report-timestamp",
        "future-block-and-future-timestamp",
        "exact-block-end-boundary",
        "exact-server-time-boundary",
        "equivalent-timezone-offset",
    ],
)
def test_new_report_temporal_eligibility(
    api,
    monkeypatch,
    end_hour,
    reported_at,
    outcome,
    completed,
    expected_status,
):
    from app.infrastructure.repositories import (
        study_session_report_repository as report_module,
    )

    client, ids, engine = api

    # A deterministic trusted server clock.
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            fixed = at(15)
            if tz is None:
                return fixed.replace(tzinfo=None)
            return fixed.astimezone(tz)

    monkeypatch.setattr(report_module, "datetime", FixedDateTime)

    # Configure only the synthetic archived block in this test.
    with Session(engine) as session, session.begin():
        block = session.get(
            StudyPlanRevisionBlockRecord,
            (ids["revision_1"], ids["shared_block"]),
        )
        assert block is not None
        block.start_at = at(end_hour - 1)
        block.end_at = at(end_hour)

    before = planning_state(engine)

    assert report_count(engine) == 0

    request = payload(outcome, completed)
    request["reported_at"] = reported_at

    response = client.put(
        report_url(ids),
        headers=HEADERS,
        json=request,
    )

    expected_count = 1 if expected_status == 200 else 0

    # Reporting must never rewrite plan history.
    assert planning_state(engine) == before

    # Verify HTTP behaviour and actual persistence together.
    assert (
        response.status_code,
        report_count(engine),
    ) == (
        expected_status,
        expected_count,
    ), response.text

    if expected_status == 200:
        assert response.json()["completed_minutes"] == completed
        assert response.json()["planned_minutes"] == 60
