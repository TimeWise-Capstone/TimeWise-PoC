"""Explicit student self-registration (POST /api/v1/account) tests.

Offline: locally signed RS256 tokens, stubbed JWKS, temporary SQLite.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt import PyJWKClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.infrastructure.models.account_registration_event import (
    AccountRegistrationEventRecord,
)
from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base
from app.infrastructure.repositories.student_registration_repository import (
    SqlAlchemyStudentRegistrationRepository,
)
from app.main import create_app
from app.security.oidc_tokens import (
    OIDCAccessTokenVerifier,
    OIDCResourceConfiguration,
    VerifiedAccessToken,
)

ISSUER = "https://idp.example.test/tenant/"
AUDIENCE = "https://api.example.test"
JWKS_URI = "https://idp.example.test/tenant/.well-known/jwks.json"


@pytest.fixture
def oidc(monkeypatch, tmp_path):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "production")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "oidc")
    monkeypatch.setenv("TIMEWISE_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("TIMEWISE_OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("TIMEWISE_OIDC_JWKS_URI", JWKS_URI)
    monkeypatch.setenv("TIMEWISE_SELF_REGISTRATION", "enabled")
    monkeypatch.setenv(
        "TIMEWISE_DATABASE_URL", f"sqlite+pysqlite:///{tmp_path / 'account.db'}"
    )
    application = create_app()
    engine = application.state.database_engine_manager.get_engine()
    Base.metadata.create_all(engine)

    existing = uuid4()
    with Session(engine) as session:
        session.add(StudentRecord(id=existing))
        session.flush()
        session.add(
            ExternalIdentityRecord(
                issuer=ISSUER, subject="existing-student", student_id=existing
            )
        )
        session.commit()

    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    jwk.update({"kid": "test-key", "alg": "RS256", "use": "sig"})
    jwks_client = PyJWKClient(JWKS_URI, cache_jwk_set=False, timeout=1)
    monkeypatch.setattr(jwks_client, "fetch_data", lambda: {"keys": [jwk]})
    verifier = OIDCAccessTokenVerifier(
        OIDCResourceConfiguration(issuer=ISSUER, audience=AUDIENCE, jwks_uri=JWKS_URI),
        jwks_client=jwks_client,
    )
    monkeypatch.setattr(
        application.state.oidc_verifier_manager, "get_verifier", lambda: verifier
    )
    with TestClient(application) as client:
        yield client, private, engine, existing


def token(private, subject="new-student", **overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": ISSUER,
        "sub": subject,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=10),
    }
    claims.update(overrides)
    return jwt.encode(
        claims, private, algorithm="RS256", headers={"typ": "at+jwt", "kid": "test-key"}
    )


def auth(value):
    return {"Authorization": f"Bearer {value}"}


def count(engine, model):
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(model))


def test_new_identity_registers_and_can_then_use_protected_apis(oidc):
    client, private, engine, _ = oidc
    headers = auth(token(private, "new-student"))

    assert client.get("/api/v1/account", headers=headers).status_code == 403
    assert client.get("/api/v1/courses", headers=headers).status_code == 403

    created = client.post("/api/v1/account", headers=headers)
    assert created.status_code == 201, created.text
    assert created.json() == {"registered": True, "created": True}

    assert client.get("/api/v1/account", headers=headers).json() == {
        "registered": True,
        "created": False,
    }
    courses = client.get("/api/v1/courses", headers=headers)
    assert courses.status_code == 200, courses.text
    assert courses.json() == []

    with Session(engine) as session:
        event = session.scalars(select(AccountRegistrationEventRecord)).one()
        link = session.scalars(
            select(ExternalIdentityRecord).where(
                ExternalIdentityRecord.subject == "new-student"
            )
        ).one()
        assert event.student_id == link.student_id
        assert (event.issuer, event.subject, event.event_type) == (
            ISSUER,
            "new-student",
            "self_registered",
        )
        assert event.created_at is not None


def test_registration_is_idempotent(oidc):
    client, private, engine, _ = oidc
    headers = auth(token(private, "repeat-student"))
    students_before = count(engine, StudentRecord)

    assert client.post("/api/v1/account", headers=headers).status_code == 201
    again = client.post("/api/v1/account", headers=headers)
    assert again.status_code == 200
    assert again.json() == {"registered": True, "created": False}

    assert count(engine, StudentRecord) == students_before + 1
    assert count(engine, AccountRegistrationEventRecord) == 1


def test_existing_identity_is_not_reregistered(oidc):
    client, private, engine, existing = oidc
    response = client.post("/api/v1/account", headers=auth(token(private, "existing-student")))
    assert response.status_code == 200
    assert response.json() == {"registered": True, "created": False}
    assert count(engine, AccountRegistrationEventRecord) == 0
    assert count(engine, StudentRecord) == 1


def test_client_supplied_student_id_is_ignored(oidc):
    client, private, engine, existing = oidc
    response = client.post(
        "/api/v1/account",
        headers=auth(token(private, "hijacker")),
        json={"student_id": str(existing)},
    )
    assert response.status_code == 201
    with Session(engine) as session:
        linked = session.scalar(
            select(ExternalIdentityRecord.student_id).where(
                ExternalIdentityRecord.subject == "hijacker"
            )
        )
    assert linked is not None and linked != existing


def test_registration_disabled_by_default(oidc, monkeypatch):
    client, private, engine, _ = oidc
    monkeypatch.delenv("TIMEWISE_SELF_REGISTRATION")
    response = client.post("/api/v1/account", headers=auth(token(private)))
    assert response.status_code == 403
    assert "Self-registration is disabled" in response.json()["detail"]
    assert count(engine, StudentRecord) == 1


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer not-a-jwt"}])
def test_registration_requires_valid_token(oidc, headers):
    client, _, engine, _ = oidc
    assert client.post("/api/v1/account", headers=headers).status_code == 401
    assert count(engine, StudentRecord) == 1


def test_registration_rejects_wrong_audience_and_expired(oidc):
    client, private, engine, _ = oidc
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    for bad in (
        token(private, aud="https://elsewhere.example.test"),
        token(private, exp=past),
        token(private, iss="https://attacker.example.test/"),
    ):
        assert client.post("/api/v1/account", headers=auth(bad)).status_code == 401
    assert count(engine, StudentRecord) == 1


def test_registration_storage_failure_fails_closed(oidc, monkeypatch):
    client, private, *_ = oidc
    manager = client.app.state.database_engine_manager
    monkeypatch.setattr(
        manager,
        "get_engine",
        lambda: (_ for _ in ()).throw(RuntimeError("unavailable")),
    )
    response = client.post("/api/v1/account", headers=auth(token(private)))
    assert response.status_code == 503


def test_concurrent_registration_returns_winner(oidc, monkeypatch):
    """If another request links the identity between lookup and insert,
    the unique constraint fires and the existing link is returned."""
    from app.infrastructure.repositories import (
        student_registration_repository as module,
    )

    _, _, engine, _ = oidc
    identity = VerifiedAccessToken(issuer=ISSUER, subject="racer")

    with Session(engine) as first:
        winner = SqlAlchemyStudentRegistrationRepository(first).register(identity)
    assert winner.created

    real_lookup = module.SqlAlchemyExternalIdentityRepository
    calls = []

    class StaleFirstLookup(real_lookup):
        def resolve_student_id(self, identity):
            calls.append(identity)
            return None if len(calls) == 1 else super().resolve_student_id(identity)

    monkeypatch.setattr(module, "SqlAlchemyExternalIdentityRepository", StaleFirstLookup)

    with Session(engine) as second:
        result = SqlAlchemyStudentRegistrationRepository(second).register(identity)

    assert len(calls) == 2
    assert result.created is False
    assert result.student_id == winner.student_id
    assert count(engine, AccountRegistrationEventRecord) == 1


def test_local_demo_post_confirms_demo_student(monkeypatch):
    demo_token = "demo-token-" + "x" * 40
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", demo_token)
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(uuid4()))
    with TestClient(create_app()) as client:
        ok = client.post("/api/v1/account", headers=auth(demo_token))
        assert ok.status_code == 200
        assert ok.json() == {"registered": True, "created": False}
        assert client.get("/api/v1/account", headers=auth(demo_token)).status_code == 200
        assert client.post("/api/v1/account", headers=auth("wrong" * 10)).status_code == 401


def test_unconfigured_mode_fails_closed(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "production")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    with TestClient(create_app()) as client:
        assert client.post("/api/v1/account", headers=auth("anything")).status_code == 503
