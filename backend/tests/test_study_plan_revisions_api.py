"""Isolated HTTP verification for FA2 revision discovery.

Uses real SQLAlchemy persistence in a disposable in-memory SQLite
database, with actual local-demo authentication and FastAPI routing.
"""

import hashlib
import json

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1 import study_plan_revisions
from app.main import create_app
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval

from app.infrastructure.models import assessment  # noqa: F401
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.models.study_plan_revision import (
    StudyPlanRevisionRecord,
)
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.scheduling_inputs_writer import (
    SqlAlchemySchedulingInputsWriter,
)
from app.infrastructure.repositories.study_plan_repository import (
    SqlAlchemyStudyPlanRepository,
)


TOKEN = "test-only-revision-discovery-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


def at(hour):
    return datetime(2026, 11, 24, hour, tzinfo=timezone.utc)


def snapshot(task_id):
    return {
        "schema_version": 1,
        "evaluated_at": at(8).isoformat(),
        "priorities": [],
        "allocations": [
            {
                "task_id": str(task_id),
                "allocated_minutes": 60,
                "unallocated_minutes": 60,
            },
        ],
    }


def plan(student_id, plan_id, task_id, block_id, start):
    return StudyPlan(
        id=plan_id,
        student_id=student_id,
        blocks=(
            StudyBlock(
                id=block_id,
                student_id=student_id,
                task_id=task_id,
                interval=TimeInterval(
                    at(start),
                    at(start + 1),
                ),
            ),
        ),
    )


def list_url(plan_id):
    return f"/api/v1/planning/plans/{plan_id}/revisions"


def detail_url(revision_id):
    return f"/api/v1/planning/revisions/{revision_id}"


def fingerprint(engine):
    """Compare all SQLite table contents before and after HTTP reads."""

    hashes = {}

    with engine.connect() as connection:
        for table in sorted(inspect(engine).get_table_names()):
            quoted = '"' + table.replace('"', '""') + '"'

            rows = connection.execute(
                text(f"SELECT * FROM {quoted}")
            ).mappings().all()

            canonical = sorted(
                json.dumps(
                    dict(row),
                    sort_keys=True,
                    default=str,
                )
                for row in rows
            )

            hashes[table] = hashlib.sha256(
                "\n".join(canonical).encode("utf-8")
            ).hexdigest()

    return hashes


@pytest.fixture
def api(monkeypatch):
    ids = {
        name: uuid4()
        for name in (
            "owner",
            "other",
            "owner_course",
            "other_course",
            "owner_task",
            "other_task",
            "owner_plan",
            "other_plan",
            "shared_block",
            "other_block",
        )
    }

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv(
        "TIMEWISE_DEMO_STUDENT_ID",
        str(ids["owner"]),
    )

    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(engine)

    try:
        with Session(engine) as session:
            with session.begin():
                session.add_all([
                    StudentRecord(id=ids["owner"]),
                    StudentRecord(id=ids["other"]),
                ])
                session.flush()

                session.add_all([
                    CourseRecord(
                        id=ids["owner_course"],
                        student_id=ids["owner"],
                        code="M951",
                        name="Study Recovery",
                        term="Fall 2026",
                    ),
                    CourseRecord(
                        id=ids["other_course"],
                        student_id=ids["other"],
                        code="M952",
                        name="Student Isolation",
                        term="Fall 2026",
                    ),
                ])
                session.flush()

                writer = SqlAlchemySchedulingInputsWriter(session)

                for student, course, task in (
                    (
                        ids["owner"],
                        ids["owner_course"],
                        ids["owner_task"],
                    ),
                    (
                        ids["other"],
                        ids["other_course"],
                        ids["other_task"],
                    ),
                ):
                    writer.save_task_for_student(
                        student,
                        AcademicTask(
                            id=task,
                            course_id=course,
                            title="Historical academic work",
                            due_at=datetime(
                                2026, 11, 25, 18,
                                tzinfo=timezone.utc,
                            ),
                            weight_percent=Decimal("25"),
                            estimated_effort_minutes=120,
                            remaining_effort_minutes=120,
                            difficulty=3,
                        ),
                    )

                repository = SqlAlchemyStudyPlanRepository(session)

                # Revision one: original 09:00-10:00 block.
                repository.save_for_student(
                    ids["owner"],
                    plan(
                        ids["owner"],
                        ids["owner_plan"],
                        ids["owner_task"],
                        ids["shared_block"],
                        9,
                    ),
                    result_snapshot=snapshot(ids["owner_task"]),
                )

                # Revision two: same UUID, original interval preserved
                # independently from the earlier revision.
                repository.save_for_student(
                    ids["owner"],
                    plan(
                        ids["owner"],
                        ids["owner_plan"],
                        ids["owner_task"],
                        ids["shared_block"],
                        10,
                    ),
                    result_snapshot=snapshot(ids["owner_task"]),
                )

                repository.save_for_student(
                    ids["other"],
                    plan(
                        ids["other"],
                        ids["other_plan"],
                        ids["other_task"],
                        ids["other_block"],
                        9,
                    ),
                    result_snapshot=snapshot(ids["other_task"]),
                )

                session.flush()

                revisions = session.scalars(
                    select(StudyPlanRevisionRecord)
                    .where(
                        StudyPlanRevisionRecord.plan_id
                        == ids["owner_plan"]
                    )
                    .order_by(
                        StudyPlanRevisionRecord.revision_number
                    )
                ).all()

                other_revision = session.scalar(
                    select(StudyPlanRevisionRecord)
                    .where(
                        StudyPlanRevisionRecord.plan_id
                        == ids["other_plan"]
                    )
                )

                assert len(revisions) == 2
                assert other_revision is not None

                ids["revision_1"] = revisions[0].id
                ids["revision_2"] = revisions[1].id
                ids["other_revision"] = other_revision.id

        application = create_app()

        def isolated_session():
            with Session(engine) as session:
                yield session

        application.dependency_overrides[
            study_plan_revisions.get_db_session
        ] = isolated_session

        with TestClient(application) as client:
            yield client, engine, ids

        application.dependency_overrides.clear()

    finally:
        engine.dispose()


def test_list_revisions_newest_first(api):
    client, _, ids = api

    response = client.get(
        list_url(ids["owner_plan"]),
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["plan_id"] == str(ids["owner_plan"])
    assert len(payload["revisions"]) == 2

    latest, earlier = payload["revisions"]

    assert latest["revision_id"] == str(ids["revision_2"])
    assert latest["revision_number"] == 2
    assert latest["is_latest"] is True
    assert latest["snapshot_present"] is True

    assert earlier["revision_id"] == str(ids["revision_1"])
    assert earlier["revision_number"] == 1
    assert earlier["is_latest"] is False

    assert latest["recorded_at"]
    assert latest["generated_at"]


def test_historical_blocks_preserve_original_intervals(api):
    client, _, ids = api

    first = client.get(
        detail_url(ids["revision_1"]),
        headers=HEADERS,
    )

    second = client.get(
        detail_url(ids["revision_2"]),
        headers=HEADERS,
    )

    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text

    earlier = first.json()
    latest = second.json()

    assert earlier["plan_id"] == latest["plan_id"]
    assert earlier["revision_number"] == 1
    assert latest["revision_number"] == 2

    assert len(earlier["blocks"]) == 1
    assert len(latest["blocks"]) == 1

    a = earlier["blocks"][0]
    b = latest["blocks"][0]

    assert a["id"] == b["id"] == str(ids["shared_block"])
    assert a["duration_minutes"] == 60
    assert b["duration_minutes"] == 60

    assert datetime.fromisoformat(
        a["interval"]["start_at"].replace("Z", "+00:00")
    ) == at(9)

    assert datetime.fromisoformat(
        b["interval"]["start_at"].replace("Z", "+00:00")
    ) == at(10)


def test_response_does_not_expose_internal_snapshot(api):
    client, _, ids = api

    response = client.get(
        detail_url(ids["revision_2"]),
        headers=HEADERS,
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["snapshot_present"] is True
    assert "result_snapshot" not in payload
    assert "student_id" not in payload
    assert "generation_allocations" not in payload


def test_foreign_student_plan_history_returns_404(api):
    client, _, ids = api

    response = client.get(
        list_url(ids["other_plan"]),
        headers=HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Study plan not found."


def test_foreign_student_revision_returns_404(api):
    client, _, ids = api

    response = client.get(
        detail_url(ids["other_revision"]),
        headers=HEADERS,
    )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Study plan revision not found."
    )


def test_nonexistent_plan_and_revision_return_404(api):
    client, _, _ = api

    assert client.get(
        list_url(uuid4()),
        headers=HEADERS,
    ).status_code == 404

    assert client.get(
        detail_url(uuid4()),
        headers=HEADERS,
    ).status_code == 404


def test_authentication_is_required(api):
    client, _, ids = api

    assert client.get(
        list_url(ids["owner_plan"])
    ).status_code in (401, 403)

    assert client.get(
        detail_url(ids["revision_2"])
    ).status_code in (401, 403)


def test_malformed_uuid_is_rejected(api):
    client, _, _ = api

    assert client.get(
        list_url("invalid-uuid"),
        headers=HEADERS,
    ).status_code == 422

    assert client.get(
        detail_url("invalid-uuid"),
        headers=HEADERS,
    ).status_code == 422


def test_revision_discovery_does_not_modify_database(api):
    client, engine, ids = api

    before = fingerprint(engine)

    listing = client.get(
        list_url(ids["owner_plan"]),
        headers=HEADERS,
    )

    detail = client.get(
        detail_url(ids["revision_2"]),
        headers=HEADERS,
    )

    assert listing.status_code == 200
    assert detail.status_code == 200

    assert fingerprint(engine) == before


# TIM-311: Expose original explanation evidence without recalculation.

def seed_distinct_historical_snapshots(engine, ids):
    evidence = {}

    with Session(engine) as session:
        with session.begin():
            for number, score, reason, unallocated in (
                (1, "42.25", "Original capacity explanation.", 60),
                (2, "31.50", "Revised capacity explanation.", 90),
            ):
                revision_id = ids[f"revision_{number}"]

                record = session.get(
                    StudyPlanRevisionRecord,
                    revision_id,
                )

                assert record is not None

                stored = snapshot(ids["owner_task"])

                stored["evaluated_at"] = at(
                    7 + number
                ).isoformat()

                stored["priorities"] = [
                    {
                        "rank": 1,
                        "task_id": str(ids["owner_task"]),
                        "total_score": score,
                        "available_minutes_before_deadline": 60,
                        "capacity_shortfall_minutes": unallocated,
                        "contributions": [
                            {
                                "factor": "capacity",
                                "points": score,
                                "reason": reason,
                            }
                        ],
                    }
                ]

                stored["allocations"][0][
                    "unallocated_minutes"
                ] = unallocated

                # Synthetic internal-only metadata must never
                # be returned through the public response.
                stored["internal_test_metadata"] = {
                    "marker": "TIM-311-INTERNAL-ONLY"
                }

                record.result_snapshot = stored

                evidence[number] = stored

    return evidence


@pytest.mark.parametrize("number", [1, 2])
def test_historical_explanation_matches_selected_revision(
    api, number,
):
    client, engine, ids = api

    evidence = seed_distinct_historical_snapshots(
        engine, ids
    )

    expected = evidence[number]
    revision_id = ids[f"revision_{number}"]

    before = fingerprint(engine)

    response = client.get(
        detail_url(revision_id),
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    repeated = client.get(
        detail_url(revision_id),
        headers=HEADERS,
    )

    assert repeated.status_code == 200
    assert repeated.json() == payload

    assert fingerprint(engine) == before

    assert payload["revision_id"] == str(revision_id)
    assert payload["revision_number"] == number
    assert payload["snapshot_present"] is True
    assert len(payload["blocks"]) == 1

    assert "result_snapshot" not in payload
    assert "TIM-311-INTERNAL-ONLY" not in response.text

    assert payload.get("explanation_available") is True, (
        "Historical explanation availability is not exposed."
    )

    assert payload["total_scheduled_minutes"] == 60

    assert datetime.fromisoformat(
        payload["evaluated_at"]
    ) == datetime.fromisoformat(
        expected["evaluated_at"]
    )

    assert len(payload["priorities"]) == 1

    priority = payload["priorities"][0]
    original_priority = expected["priorities"][0]

    assert priority["rank"] == original_priority["rank"]
    assert priority["task_id"] == original_priority["task_id"]

    assert Decimal(str(priority["total_score"])) == Decimal(
        original_priority["total_score"]
    )

    assert priority["available_minutes_before_deadline"] == 60

    assert priority["capacity_shortfall_minutes"] == (
        original_priority["capacity_shortfall_minutes"]
    )

    assert len(priority["contributions"]) == 1

    contribution = priority["contributions"][0]

    assert contribution["factor"] == "capacity"

    assert contribution["reason"] == (
        original_priority["contributions"][0]["reason"]
    )

    assert Decimal(str(contribution["points"])) == Decimal(
        original_priority["contributions"][0]["points"]
    )

    assert payload["allocations"] == expected["allocations"]


def test_legacy_revision_has_no_fabricated_explanation(api):
    client, engine, ids = api

    with Session(engine) as session:
        with session.begin():
            revision = session.get(
                StudyPlanRevisionRecord,
                ids["revision_1"],
            )

            assert revision is not None

            revision.result_snapshot = None

    before = fingerprint(engine)

    response = client.get(
        detail_url(ids["revision_1"]),
        headers=HEADERS,
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert fingerprint(engine) == before
    assert payload["snapshot_present"] is False
    assert len(payload["blocks"]) == 1

    assert payload.get("explanation_available") is False, (
        "Legacy explanation availability is not exposed."
    )

    assert payload["evaluated_at"] is None
    assert payload["priorities"] == []
    assert payload["allocations"] == []
    assert payload["total_scheduled_minutes"] == 60


def test_historical_explanation_preserves_security_boundary(api):
    client, engine, ids = api

    seed_distinct_historical_snapshots(engine, ids)

    before = fingerprint(engine)

    owned = client.get(
        detail_url(ids["revision_1"]),
        headers=HEADERS,
    )

    assert owned.status_code == 200
    assert "result_snapshot" not in owned.json()
    assert "student_id" not in owned.json()
    assert "internal_test_metadata" not in owned.json()
    assert "TIM-311-INTERNAL-ONLY" not in owned.text

    foreign = client.get(
        detail_url(ids["other_revision"]),
        headers=HEADERS,
    )

    assert foreign.status_code == 404

    anonymous = client.get(
        detail_url(ids["revision_1"])
    )

    assert anonymous.status_code in (401, 403)

    assert fingerprint(engine) == before
