"""FA4 F-10 validation cases TC-FA4-01 to 09 against PostgreSQL.

One test per Jira test case (TWTP-39 to TWTP-47), run through the real
app, routers and repositories with two isolated students. TC-FA4-05
downloads the ~90 MB embedding model, so it only runs when
TIMEWISE_HYBRID_TESTS=1 is also set.
"""

import os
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

from app.infrastructure.database import create_database_engine
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.resource_feedback import ResourceFeedbackRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.resource_ranking import ResourceRankingManager
from app.main import create_app


pytestmark = pytest.mark.skipif(
    os.environ.get("TIMEWISE_PG_TESTS") != "1",
    reason="Requires local PostgreSQL integration environment.",
)

RECOMMENDATIONS = "/api/v1/resources/recommendations"
FEEDBACK = "/api/v1/resources/feedback"
TOKEN_A = "fa4-validation-A-" + ("a" * 32)
TOKEN_B = "fa4-validation-B-" + ("b" * 32)


@pytest.fixture
def students(monkeypatch):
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

    ids = {
        "a": uuid4(), "b": uuid4(),
        "a_course": uuid4(), "b_course": uuid4(),
        "a_task": uuid4(), "b_task": uuid4(),
    }
    tokens = {ids["a"]: TOKEN_A, ids["b"]: TOKEN_B}

    def as_student(student):
        monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", tokens[student])
        monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(student))
        return {"Authorization": f"Bearer {tokens[student]}"}

    try:
        with Session(engine) as session, session.begin():
            session.add_all([
                StudentRecord(id=ids["a"]),
                StudentRecord(id=ids["b"]),
            ])

        with TestClient(create_app()) as client:
            for student, course, code, name in (
                (ids["a"], ids["a_course"], "PROG24178", "Java Programming"),
                (ids["b"], ids["b_course"], "MATH1000", "Calculus"),
            ):
                response = client.put(
                    f"/api/v1/courses/{course}",
                    headers=as_student(student),
                    json={"code": code, "name": name, "term": "Fall 2026"},
                )
                assert response.status_code == 200, response.text

        due = datetime.now(timezone.utc) + timedelta(days=7)

        with Session(engine) as session, session.begin():
            for task, student, course, title in (
                (ids["a_task"], ids["a"], ids["a_course"], "Recursion lab"),
                (ids["b_task"], ids["b"], ids["b_course"], "Limits assignment"),
            ):
                session.add(AcademicTaskRecord(
                    id=task, student_id=student, course_id=course,
                    source_assessment_id=None, title=title, due_at=due,
                    weight_percent=Decimal("15.00"),
                    estimated_effort_minutes=120,
                    remaining_effort_minutes=120, difficulty=3,
                ))

        yield engine, ids, as_student

    finally:
        student_ids = [ids["a"], ids["b"]]

        with Session(engine) as session, session.begin():
            for model in (
                ResourceFeedbackRecord,
                AcademicTaskRecord,
                CourseRecord,
            ):
                session.execute(
                    delete(model).where(model.student_id.in_(student_ids))
                )
            session.execute(
                delete(StudentRecord).where(StudentRecord.id.in_(student_ids))
            )

        engine.dispose()


def _titles(response):
    return [
        item["resource"]["title"]
        for item in response.json()["recommendations"]
    ]


def _counts(engine, student):
    with Session(engine) as session:
        return tuple(
            session.scalar(
                select(func.count())
                .select_from(model)
                .where(model.student_id == student)
            )
            for model in (ResourceFeedbackRecord, AcademicTaskRecord)
        )


def _recursion_by_course(client, headers, ids):
    return client.post(RECOMMENDATIONS, headers=headers, json={
        "topic": "recursion",
        "course_id": str(ids["a_course"]),
        "difficulty": 2,
        "preferred_format": "article",
    })


def test_tc_fa4_01_request_with_course_or_task_context(students):
    _, ids, as_student = students
    a = as_student(ids["a"])

    with TestClient(create_app()) as client:
        by_course = _recursion_by_course(client, a, ids)
        by_task = client.post(RECOMMENDATIONS, headers=a, json={
            "topic": "recursion", "task_id": str(ids["a_task"]),
        })

    assert by_course.status_code == 200, by_course.text
    assert by_course.json()["fallback_used"] is False
    assert 1 <= len(_titles(by_course)) <= 5

    assert by_task.status_code == 200, by_task.text
    assert 1 <= len(_titles(by_task)) <= 5


@pytest.mark.parametrize("body", [
    {"topic": "a"},
    {"topic": "recursion", "difficulty": 7},
    {"topic": "recursion", "secret": "x"},
    {"topic": "!!"},
    {"topic": "recursion", "preferred_format": "podcast"},
], ids=[
    "topic-too-short",
    "difficulty-out-of-range",
    "unknown-field",
    "no-searchable-word",
    "unknown-format",
])
def test_tc_fa4_02_invalid_requests_are_rejected(students, body):
    engine, ids, as_student = students
    before = _counts(engine, ids["a"])

    with TestClient(create_app()) as client:
        response = client.post(
            RECOMMENDATIONS, headers=as_student(ids["a"]), json=body,
        )

    assert response.status_code == 422, response.text
    assert _counts(engine, ids["a"]) == before


def test_tc_fa4_03_unauthorized_requests_are_rejected(students):
    _, ids, as_student = students
    a = as_student(ids["a"])

    with TestClient(create_app()) as client:
        no_token = client.post(RECOMMENDATIONS, json={"topic": "recursion"})
        bad_token = client.post(
            RECOMMENDATIONS,
            json={"topic": "recursion"},
            headers={"Authorization": "Bearer wrong-token-" + ("x" * 30)},
        )
        other_course = client.post(RECOMMENDATIONS, headers=a, json={
            "topic": "calculus", "course_id": str(ids["b_course"]),
        })
        other_task = client.post(RECOMMENDATIONS, headers=a, json={
            "topic": "limits", "task_id": str(ids["b_task"]),
        })

    assert no_token.status_code == 401
    assert bad_token.status_code == 401

    # 404, so A can't learn that B's course or task exists.
    assert other_course.status_code == 404
    assert other_task.status_code == 404
    assert "Calculus" not in other_course.text
    assert "Limits" not in other_task.text


def test_tc_fa4_04_ranked_recommendations_with_reasons(students):
    _, ids, as_student = students

    with TestClient(create_app()) as client:
        response = _recursion_by_course(client, as_student(ids["a"]), ids)

    items = response.json()["recommendations"]
    scores = [item["score"] for item in items]

    assert 1 <= len(items) <= 5
    assert scores == sorted(scores, reverse=True)

    for item in items:
        assert item["resource"]["title"]
        assert item["resource"]["url"].startswith("https://")
        assert item["reasons"]

    assert items[0]["reasons"][0].startswith("Matches your topic")
    assert any(
        "preferred format (article)" in reason
        for item in items
        for reason in item["reasons"]
    )


@pytest.mark.skipif(
    os.environ.get("TIMEWISE_HYBRID_TESTS") != "1",
    reason="Downloads the ~90 MB embedding model; run locally.",
)
@pytest.mark.parametrize("topic,relevant", [
    (
        "recursive functions in java",
        {"Recursion", "Learn Java", "The Java Tutorials"},
    ),
    ("how to manage my time", {"Learning How to Learn"}),
])
def test_tc_fa4_05_hybrid_ranks_paraphrased_topics(
    students, monkeypatch, topic, relevant,
):
    _, ids, as_student = students
    monkeypatch.setenv("TIMEWISE_RESOURCE_RANKING", "hybrid")
    app = create_app()

    with TestClient(app) as client:
        strategy = app.state.resource_ranking_manager.get_strategy()
        response = client.post(
            RECOMMENDATIONS,
            headers=as_student(ids["a"]),
            json={"topic": topic},
        )

    assert type(strategy).__name__ == "HybridRankingStrategy"
    assert response.status_code == 200, response.text
    assert response.json()["fallback_used"] is False
    assert relevant & set(_titles(response))


@pytest.mark.parametrize("topic", ["organic chemistry", "french grammar"])
def test_tc_fa4_06_labelled_fallback_when_nothing_matches(students, topic):
    _, ids, as_student = students

    with TestClient(create_app()) as client:
        response = client.post(
            RECOMMENDATIONS,
            headers=as_student(ids["a"]),
            json={"topic": topic},
        )

    body = response.json()

    assert response.status_code == 200, response.text
    assert body["fallback_used"] is True
    assert body["recommendations"]
    assert all(item["is_fallback"] for item in body["recommendations"])


def test_tc_fa4_07_keyword_ranking_when_model_unavailable(
    students, monkeypatch,
):
    _, ids, as_student = students

    def broken_embedder():
        raise RuntimeError("simulated model load failure")

    monkeypatch.setenv("TIMEWISE_RESOURCE_RANKING", "hybrid")
    broken = create_app()
    broken.state.resource_ranking_manager = ResourceRankingManager(
        embedder_factory=broken_embedder,
    )

    with TestClient(broken) as client:
        degraded = client.post(
            RECOMMENDATIONS,
            headers=as_student(ids["a"]),
            json={"topic": "recursion"},
        )
        strategy = broken.state.resource_ranking_manager.get_strategy()

    monkeypatch.setenv("TIMEWISE_RESOURCE_RANKING", "keyword")

    with TestClient(create_app()) as client:
        keyword = client.post(
            RECOMMENDATIONS,
            headers=as_student(ids["a"]),
            json={"topic": "recursion"},
        )

    assert degraded.status_code == 200, degraded.text
    assert degraded.json()["fallback_used"] is False
    assert _titles(degraded)
    assert type(strategy).__name__ == "KeywordRankingStrategy"
    assert _titles(keyword) == _titles(degraded)


def _save_and_update_feedback(client, headers, ids):
    recommended = _recursion_by_course(client, headers, ids)
    resource_id = recommended.json()["recommendations"][0]["resource"]["id"]

    saved = client.post(FEEDBACK, headers=headers, json={
        "resource_id": resource_id, "helpful": True, "topic": "recursion",
    })
    updated = client.post(FEEDBACK, headers=headers, json={
        "resource_id": resource_id, "helpful": False, "topic": "recursion",
        "comment": "Too basic for me.",
    })

    return resource_id, saved, updated


def test_tc_fa4_08_feedback_saved_and_updated_without_duplicates(students):
    _, ids, as_student = students
    a = as_student(ids["a"])

    with TestClient(create_app()) as client:
        _, saved, updated = _save_and_update_feedback(client, a, ids)
        listing = client.get(FEEDBACK, headers=a)

    assert saved.status_code == 200, saved.text
    assert saved.json()["helpful"] is True

    assert updated.status_code == 200, updated.text
    assert updated.json()["id"] == saved.json()["id"]
    assert updated.json()["helpful"] is False
    assert updated.json()["comment"] == "Too basic for me."

    assert listing.status_code == 200
    assert len(listing.json()) == 1
    assert listing.json()[0]["helpful"] is False


def test_tc_fa4_09_feedback_private_and_validated(students):
    _, ids, as_student = students

    with TestClient(create_app()) as client:
        a = as_student(ids["a"])
        resource_id, _, _ = _save_and_update_feedback(client, a, ids)
        a_before = client.get(FEEDBACK, headers=a).json()

        b = as_student(ids["b"])
        b_list = client.get(FEEDBACK, headers=b)
        unknown = client.post(FEEDBACK, headers=b, json={
            "resource_id": str(uuid4()), "helpful": True, "topic": "limits",
        })
        too_long = client.post(FEEDBACK, headers=b, json={
            "resource_id": resource_id, "helpful": True, "topic": "limits",
            "comment": "x" * 501,
        })
        no_token = client.get(FEEDBACK)

        a_after = client.get(FEEDBACK, headers=as_student(ids["a"])).json()

    assert b_list.status_code == 200
    assert b_list.json() == []
    assert unknown.status_code == 404
    assert too_long.status_code == 422
    assert no_token.status_code == 401
    assert a_after == a_before
