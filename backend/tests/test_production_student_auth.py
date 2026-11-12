"""Offline end-to-end FastAPI access-token + registered-student tests."""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt import PyJWKClient
from sqlalchemy.orm import Session

from app.infrastructure.models.course import CourseRecord
from app.infrastructure.models.external_identity import ExternalIdentityRecord
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.orm_base import Base
from app.main import create_app
from app.security.oidc_tokens import OIDCAccessTokenVerifier, OIDCResourceConfiguration

ISSUER = "https://idp.example.test/tenant"
AUDIENCE = "https://api.example.test"
JWKS_URI = "https://idp.example.test/tenant/keys"


@pytest.fixture
def environment(monkeypatch, tmp_path):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "production")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "oidc")
    monkeypatch.setenv("TIMEWISE_OIDC_ISSUER", ISSUER)
    monkeypatch.setenv("TIMEWISE_OIDC_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("TIMEWISE_OIDC_JWKS_URI", JWKS_URI)
    monkeypatch.setenv("TIMEWISE_DATABASE_URL", f"sqlite+pysqlite:///{tmp_path / 'auth.db'}")
    application = create_app()
    engine = application.state.database_engine_manager.get_engine()
    Base.metadata.create_all(engine)
    first, second = uuid4(), uuid4()
    with Session(engine) as session:
        session.add_all([StudentRecord(id=first), StudentRecord(id=second)])
        session.flush()
        session.add_all([
            ExternalIdentityRecord(issuer=ISSUER, subject="student-one", student_id=first),
            ExternalIdentityRecord(issuer=ISSUER, subject="student-two", student_id=second),
            CourseRecord(id=uuid4(), student_id=first, code="CS101", name="Student one", term="Fall"),
            CourseRecord(id=uuid4(), student_id=second, code="CS202", name="Student two", term="Fall"),
        ])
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
    monkeypatch.setattr(application.state.oidc_verifier_manager, "get_verifier", lambda: verifier)
    with TestClient(application) as client:
        yield client, private, first, second


def token(private, subject="student-one", **overrides):
    now = datetime.now(timezone.utc)
    claims = {"iss": ISSUER, "sub": subject, "aud": AUDIENCE,
              "iat": now, "exp": now + timedelta(minutes=10)}
    claims.update(overrides)
    return jwt.encode(claims, private, algorithm="RS256", headers={"typ": "at+jwt", "kid": "test-key"})


def auth(value):
    return {"Authorization": f"Bearer {value}"}


def test_production_identity_and_course_isolation(environment):
    client, private, first, second = environment
    first_response = client.get("/api/v1/courses", headers=auth(token(private, "student-one")))
    second_response = client.get("/api/v1/courses", headers=auth(token(private, "student-two")))
    assert first_response.status_code == 200, first_response.text
    assert second_response.status_code == 200, second_response.text
    assert [x["code"] for x in first_response.json()] == ["CS101"]
    assert [x["code"] for x in second_response.json()] == ["CS202"]
    assert first != second


def test_unknown_identity_not_auto_provisioned(environment):
    client, private, _, _ = environment
    response = client.get("/api/v1/courses", headers=auth(token(private, "unregistered")))
    assert response.status_code == 403
    assert response.json()["detail"] == "Student account is not provisioned."


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer bad-token"}])
def test_missing_or_invalid_production_token_returns_401(environment, headers):
    client, *_ = environment
    response = client.get("/api/v1/courses", headers=headers)
    assert response.status_code == 401


def test_production_rejects_wrong_audience_and_expired_tokens(environment):
    client, private, *_ = environment
    expired = datetime.now(timezone.utc) - timedelta(minutes=10)
    for bad in [token(private, aud="https://elsewhere.example.test"),
                token(private, exp=expired)]:
        assert client.get("/api/v1/courses", headers=auth(bad)).status_code == 401


def test_production_demo_token_rejected(environment, monkeypatch):
    client, _, *_ = environment
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", "test-demo-secret-" + "z" * 40)
    assert client.get("/api/v1/courses", headers=auth("test-demo-secret-" + "z" * 40)).status_code == 401


def test_missing_oidc_configuration_fails_closed(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "production")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "oidc")
    for key in ("TIMEWISE_OIDC_ISSUER", "TIMEWISE_OIDC_AUDIENCE", "TIMEWISE_OIDC_JWKS_URI"):
        monkeypatch.delenv(key, raising=False)
    with TestClient(create_app()) as client:
        response = client.get("/api/v1/courses", headers=auth("anything"))
        assert response.status_code == 503
        assert response.json()["detail"] == "Student authentication is not configured."


def test_unsupported_auth_mode_fails_closed(monkeypatch):
    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "production")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    with TestClient(create_app()) as client:
        assert client.get("/api/v1/courses", headers=auth("anything")).status_code == 503


def test_production_missing_database_fails_closed(environment, monkeypatch):
    client, private, *_ = environment
    manager = client.app.state.database_engine_manager
    monkeypatch.setattr(manager, "get_engine", lambda: (_ for _ in ()).throw(RuntimeError("unavailable")))
    response = client.get("/api/v1/courses", headers=auth(token(private)))
    assert response.status_code == 503
    assert response.json()["detail"] == "Student identity storage is unavailable."
