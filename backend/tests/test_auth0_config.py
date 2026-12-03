"""Tests for the Auth0 tenant configuration adapter."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWKClient

from app.security.auth0_config import Auth0TenantConfiguration
from app.security.oidc_tokens import (
    AuthenticationConfigurationError,
    InvalidAccessToken,
    OIDCAccessTokenVerifier,
)


AUTH0_ISSUER = "https://timewise-prod.us.auth0.com/"
API_AUDIENCE = "https://api.timewise.app"
SUBJECT = "auth0|65f0abc123deadbeef"


def test_issuer_without_trailing_slash_is_rejected():
    with pytest.raises(AuthenticationConfigurationError):
        Auth0TenantConfiguration(
            issuer="https://timewise-prod.us.auth0.com",
            audience=API_AUDIENCE,
        )


def test_non_auth0_host_is_rejected():
    with pytest.raises(AuthenticationConfigurationError):
        Auth0TenantConfiguration(
            issuer="https://login.example.com/",
            audience=API_AUDIENCE,
        )


def test_http_scheme_is_rejected():
    with pytest.raises(AuthenticationConfigurationError):
        Auth0TenantConfiguration(
            issuer="http://timewise-prod.us.auth0.com/",
            audience=API_AUDIENCE,
        )


def test_blank_audience_is_rejected():
    with pytest.raises(AuthenticationConfigurationError):
        Auth0TenantConfiguration(
            issuer=AUTH0_ISSUER,
            audience="   ",
        )


def test_jwks_uri_is_derived_from_issuer():
    config = Auth0TenantConfiguration(
        issuer=AUTH0_ISSUER, audience=API_AUDIENCE
    )
    assert config.jwks_uri == (
        "https://timewise-prod.us.auth0.com/.well-known/jwks.json"
    )


def test_from_environment_reads_oidc_vars():
    config = Auth0TenantConfiguration.from_environment({
        "TIMEWISE_OIDC_ISSUER": AUTH0_ISSUER,
        "TIMEWISE_OIDC_AUDIENCE": API_AUDIENCE,
    })
    assert config.issuer == AUTH0_ISSUER
    assert config.audience == API_AUDIENCE


@pytest.fixture(scope="module")
def keypair():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(
        private.public_key(), as_dict=True
    )
    jwk.update({"kid": "auth0-test-key", "use": "sig", "alg": "RS256"})
    return private, {"keys": [jwk]}


@pytest.fixture
def auth0_verifier(keypair, monkeypatch):
    _, jwks = keypair
    tenant = Auth0TenantConfiguration(
        issuer=AUTH0_ISSUER, audience=API_AUDIENCE
    )
    resource = tenant.to_resource_configuration()
    client = PyJWKClient(resource.jwks_uri, cache_jwk_set=False, timeout=1)
    monkeypatch.setattr(client, "fetch_data", lambda: jwks)
    return OIDCAccessTokenVerifier(resource, jwks_client=client)


def _issue_auth0_access_token(private, **overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": AUTH0_ISSUER,
        "aud": API_AUDIENCE,
        "sub": SUBJECT,
        "iat": now,
        "exp": now + timedelta(minutes=15),
        "azp": "spa-client-id",
        "scope": "openid profile",
    }
    claims.update(overrides)
    headers = {"typ": "at+jwt", "kid": "auth0-test-key"}
    return jwt.encode(claims, private, algorithm="RS256", headers=headers)


def test_rfc9068_auth0_token_is_accepted(auth0_verifier, keypair):
    token = _issue_auth0_access_token(keypair[0])
    result = auth0_verifier.verify(token)
    assert result.issuer == AUTH0_ISSUER
    assert result.subject == SUBJECT


def test_default_auth0_jwt_typ_is_rejected(auth0_verifier, keypair):
    """Auth0's default (non-RFC 9068) access tokens use typ=JWT."""
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "iss": AUTH0_ISSUER,
            "aud": API_AUDIENCE,
            "sub": SUBJECT,
            "iat": now,
            "exp": now + timedelta(minutes=15),
        },
        keypair[0],
        algorithm="RS256",
        headers={"typ": "JWT", "kid": "auth0-test-key"},
    )
    with pytest.raises(InvalidAccessToken):
        auth0_verifier.verify(token)


def test_wrong_audience_is_rejected(auth0_verifier, keypair):
    token = _issue_auth0_access_token(
        keypair[0], aud="https://api.different.example"
    )
    with pytest.raises(InvalidAccessToken):
        auth0_verifier.verify(token)
