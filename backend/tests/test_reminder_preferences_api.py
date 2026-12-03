"""Tests for the FA3 reminder-preferences endpoints (sqlite, no postgres)."""

from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

# needed so create_all knows about every foreign key target
from app.infrastructure.models import (  # noqa: F401
    academic_task,
    assessment,
    availability,
    commitment,
    course,
    reminder_preference,
    student,
    study_block,
    study_plan,
)
from app.api.v1 import reminder_preferences
from app.infrastructure.models.reminder_preference import (
    ReminderPreferenceRecord,
)
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")

TOKEN = "test-only-" + ("A" * 40)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

PATH = "/api/v1/analytics/reminder-preferences"

BODY = {
    "lead_time_minutes": 60,
    "in_app_enabled": True,
    "email_summary_enabled": True,
    "push_enabled": False,
}


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", TOKEN)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session, session.begin():
        session.add_all([StudentRecord(id=STUDENT), StudentRecord(id=OTHER)])

    app = FastAPI()
    app.include_router(reminder_preferences.router)

    def test_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[
        reminder_preferences.get_db_session
    ] = test_session

    try:
        with TestClient(app) as client:
            yield client, engine
    finally:
        engine.dispose()


@pytest.mark.parametrize("method", ["GET", "PUT"])
def test_requires_auth(api, method):
    client, _ = api
    response = client.request(
        method,
        PATH,
        json=BODY if method == "PUT" else None,
    )
    assert response.status_code == 401


def test_get_returns_defaults_when_no_row_exists(api):
    client, _ = api
    response = client.get(PATH, headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == {
        "lead_time_minutes": 15,
        "in_app_enabled": True,
        "email_summary_enabled": False,
        "push_enabled": False,
    }


def test_put_creates_a_row(api):
    client, engine = api
    response = client.put(PATH, headers=HEADERS, json=BODY)

    assert response.status_code == 200
    assert response.json() == BODY

    with Session(engine) as session:
        row = session.get(ReminderPreferenceRecord, STUDENT)
        assert row.lead_time_minutes == 60
        assert row.email_summary_enabled is True


def test_put_updates_existing_row(api):
    client, engine = api
    client.put(PATH, headers=HEADERS, json=BODY)
    client.put(
        PATH,
        headers=HEADERS,
        json={**BODY, "lead_time_minutes": 30, "push_enabled": True},
    )

    response = client.get(PATH, headers=HEADERS)
    assert response.json()["lead_time_minutes"] == 30
    assert response.json()["push_enabled"] is True

    with Session(engine) as session:
        rows = session.scalars(select(ReminderPreferenceRecord)).all()
        assert len(rows) == 1


@pytest.mark.parametrize("bad", [
    {"lead_time_minutes": -1},
    {"lead_time_minutes": 1441},
])
def test_put_rejects_out_of_range_lead_time(api, bad):
    client, engine = api
    response = client.put(PATH, headers=HEADERS, json={**BODY, **bad})
    assert response.status_code == 422

    with Session(engine) as session:
        assert session.scalars(select(ReminderPreferenceRecord)).all() == []


def test_other_students_row_is_not_returned(api):
    client, engine = api
    with Session(engine) as session, session.begin():
        session.add(ReminderPreferenceRecord(
            student_id=OTHER,
            lead_time_minutes=120,
            in_app_enabled=False,
            email_summary_enabled=True,
            push_enabled=True,
        ))

    response = client.get(PATH, headers=HEADERS)
    # defaults, not OTHER's row
    assert response.json() == {
        "lead_time_minutes": 15,
        "in_app_enabled": True,
        "email_summary_enabled": False,
        "push_enabled": False,
    }
