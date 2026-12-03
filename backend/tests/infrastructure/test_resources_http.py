"""FA4 HTTP flow against a real (in-memory SQLite) database.

Uses the real repositories and the migration's seed catalog, so the
request -> recommendations -> feedback -> reload path is exercised
end to end without touching any PostgreSQL development database.
"""

import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.v1 import resources
from app.application.resources.ranking import KeywordRankingStrategy
from app.infrastructure.models.academic_task import AcademicTaskRecord
from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.learning_resource import LearningResourceRecord
from app.infrastructure.models.resource_feedback import ResourceFeedbackRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COURSE_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")
OTHER_COURSE_ID = UUID("dddddddd-dddd-4ddd-8ddd-dddddddddddd")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

MIGRATION = (
    Path(__file__).resolve().parents[2]
    / "migrations/versions/a4f7c2e91b3d_add_fa4_learning_resources.py"
)


def _seed_rows() -> list[dict]:
    spec = importlib.util.spec_from_file_location("fa4_migration", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return [
        {
            "id": uuid5(NAMESPACE_URL, url),
            "title": title,
            "url": url,
            "provider": provider,
            "format": fmt,
            "topics": topics,
            "description": description,
            "difficulty": difficulty,
            "is_general": general,
        }
        for (
            title, url, provider, fmt, topics,
            description, difficulty, general,
        ) in module.SEED_RESOURCES
    ]


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(
        engine, "connect",
        lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"),
    )
    Base.metadata.create_all(
        engine,
        tables=[
            StudentRecord.__table__,
            CourseRecord.__table__,
            AcademicTaskRecord.__table__,
            LearningResourceRecord.__table__,
            ResourceFeedbackRecord.__table__,
        ],
    )

    with Session(engine) as session, session.begin():
        session.add_all([StudentRecord(id=STUDENT), StudentRecord(id=OTHER)])
        session.flush()
        session.add_all([
            CourseRecord(
                id=COURSE_ID, student_id=STUDENT,
                code="PROG24178", name="Java Programming", term="Fall 2026",
            ),
            CourseRecord(
                id=OTHER_COURSE_ID, student_id=OTHER,
                code="MATH1000", name="Calculus", term="Fall 2026",
            ),
        ])
        session.add_all(
            LearningResourceRecord(**row) for row in _seed_rows()
        )

    application = FastAPI()
    application.include_router(resources.router)

    def test_session():
        with Session(engine) as session:
            yield session

    application.dependency_overrides[resources.get_db_session] = test_session
    # These assertions check keyword reasons, so pin the strategy instead
    # of loading the embedding model.
    application.dependency_overrides[resources.get_ranking_strategy] = (
        KeywordRankingStrategy
    )

    with TestClient(application) as client:
        yield client, engine


def post_recommendations(client, **body):
    return client.post(
        "/api/v1/resources/recommendations", json=body, headers=HEADERS
    )


@pytest.mark.parametrize(
    "method,path",
    [
        ("POST", "/api/v1/resources/recommendations"),
        ("POST", "/api/v1/resources/feedback"),
        ("GET", "/api/v1/resources/feedback"),
    ],
)
def test_endpoints_require_authentication(api, method, path) -> None:
    client, _ = api

    response = client.request(method, path, json={})

    assert response.status_code == 401


def test_topic_returns_real_ranked_resources(api) -> None:
    client, _ = api

    response = post_recommendations(
        client, topic="recursion", course_id=str(COURSE_ID),
        preferred_format="article", difficulty=2,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["fallback_used"] is False
    top = body["recommendations"][0]
    assert top["resource"]["title"] == "Recursion"
    assert top["resource"]["url"].startswith("https://www.khanacademy.org/")
    assert top["reasons"][0] == "Matches your topic: recursion"
    assert "In your preferred format (article)" in top["reasons"]
    scores = [item["score"] for item in body["recommendations"]]
    assert scores == sorted(scores, reverse=True)
    assert len(scores) <= 5


def test_unmatched_topic_returns_labeled_fallback(api) -> None:
    client, _ = api

    body = post_recommendations(client, topic="medieval poetry").json()

    assert body["fallback_used"] is True
    assert body["recommendations"]
    assert all(item["is_fallback"] for item in body["recommendations"])
    assert "No close match" in body["recommendations"][0]["reasons"][0]


def test_another_students_course_is_not_found(api) -> None:
    client, _ = api

    response = post_recommendations(
        client, topic="calculus", course_id=str(OTHER_COURSE_ID)
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Course not found."


@pytest.mark.parametrize(
    "body",
    [
        {"topic": "x"},
        {"topic": "recursion", "difficulty": 9},
        {"topic": "recursion", "preferred_format": "podcast"},
        {"topic": "recursion", "student_id": str(OTHER)},
    ],
)
def test_invalid_requests_are_rejected(api, body) -> None:
    client, _ = api

    response = client.post(
        "/api/v1/resources/recommendations", json=body, headers=HEADERS
    )

    assert response.status_code == 422


def test_feedback_persists_and_retry_does_not_duplicate(api) -> None:
    client, engine = api
    resource_id = post_recommendations(client, topic="sql joins").json()[
        "recommendations"
    ][0]["resource"]["id"]

    first = client.post(
        "/api/v1/resources/feedback",
        json={"resource_id": resource_id, "helpful": True, "topic": "sql joins"},
        headers=HEADERS,
    )
    retry = client.post(
        "/api/v1/resources/feedback",
        json={
            "resource_id": resource_id, "helpful": False,
            "topic": "sql joins", "comment": "Too basic",
        },
        headers=HEADERS,
    )

    assert first.status_code == 200
    assert retry.status_code == 200
    assert retry.json()["id"] == first.json()["id"]

    # A fresh request (like a browser refresh) reads the saved state.
    saved = client.get("/api/v1/resources/feedback", headers=HEADERS).json()

    assert len(saved) == 1
    assert saved[0]["helpful"] is False
    assert saved[0]["comment"] == "Too basic"

    with Session(engine) as session:
        assert session.query(ResourceFeedbackRecord).count() == 1


def test_feedback_is_isolated_per_student(api) -> None:
    client, engine = api
    resource_id = uuid5(NAMESPACE_URL, "https://www.w3schools.com/sql/")

    with Session(engine) as session, session.begin():
        session.add(
            ResourceFeedbackRecord(
                id=UUID(int=1), student_id=OTHER, resource_id=resource_id,
                helpful=True, topic="sql",
                recorded_at=datetime(2026, 11, 12, tzinfo=timezone.utc),
            )
        )

    saved = client.get("/api/v1/resources/feedback", headers=HEADERS).json()

    assert saved == []


def test_feedback_for_unknown_resource_is_not_found(api) -> None:
    client, _ = api

    response = client.post(
        "/api/v1/resources/feedback",
        json={"resource_id": str(UUID(int=12345)), "helpful": True, "topic": "sql"},
        headers=HEADERS,
    )

    assert response.status_code == 404
