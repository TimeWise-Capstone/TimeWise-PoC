"""Offline tests for the strict, provider-neutral OAuth access-token verifier."""

from datetime import datetime, timedelta, timezone

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWKClient

from app.security.oidc_tokens import (
    AuthenticationConfigurationError,
    InvalidAccessToken,
    OIDCAccessTokenVerifier,
    OIDCResourceConfiguration,
)


ISSUER = "https://login.example.test/tenant"
AUDIENCE = "https://api.timewise.example.test"
JWKS = "https://login.example.test/tenant/keys"
SUBJECT = "external-user-123"


@pytest.fixture(scope="module")
def keypair():
    """Generate throwaway RSA key in memory; no test secret files."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    jwk.update({"kid": "test-rsa-key", "use": "sig", "alg": "RS256"})
    return private, {"keys": [jwk]}


@pytest.fixture
def verifier(keypair, monkeypatch):
    _, jwks = keypair
    client = PyJWKClient(JWKS, cache_jwk_set=False, timeout=1)
    monkeypatch.setattr(client, "fetch_data", lambda: jwks)
    config = OIDCResourceConfiguration(
        issuer=ISSUER, audience=AUDIENCE, jwks_uri=JWKS
    )
    return OIDCAccessTokenVerifier(config, jwks_client=client)


def issue(private, *, header=None, **overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": SUBJECT,
        "iat": now,
        "exp": now + timedelta(minutes=15),
    }
    claims.update(overrides)
    headers = {"typ": "at+jwt", "kid": "test-rsa-key"}
    if header:
        headers.update(header)
    return jwt.encode(claims, private, algorithm="RS256", headers=headers)


def test_valid_signed_access_token(verifier, keypair):
    token = issue(keypair[0])
    result = verifier.verify(token)
    assert result.issuer == ISSUER
    assert result.subject == SUBJECT
    assert not hasattr(result, "student_id")


@pytest.mark.parametrize("changed", [
    {"iss": "https://other.example.test"},
    {"aud": "https://different-api.example.test"},
    {"exp": datetime.now(timezone.utc) - timedelta(minutes=10)},
    {"nbf": datetime.now(timezone.utc) + timedelta(minutes=10)},
    {"sub": ""},
    {"sub": None},
    {"iat": "invalid-timestamp"},
])
def test_invalid_claims_are_rejected(verifier, keypair, changed):
    with pytest.raises(InvalidAccessToken):
        verifier.verify(issue(keypair[0], **changed))


@pytest.mark.parametrize("claim", ["exp", "iat", "sub", "aud", "iss"])
def test_missing_required_claims_are_rejected(verifier, keypair, claim):
    private = keypair[0]
    now = datetime.now(timezone.utc)
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": SUBJECT,
        "iat": now,
        "exp": now + timedelta(minutes=15),
    }
    claims.pop(claim)
    token = jwt.encode(claims, private, algorithm="RS256", headers={
        "typ": "at+jwt", "kid": "test-rsa-key"
    })
    with pytest.raises(InvalidAccessToken):
        verifier.verify(token)


def test_oidc_id_token_type_is_rejected(verifier, keypair):
    with pytest.raises(InvalidAccessToken):
        verifier.verify(issue(keypair[0], header={"typ": "JWT"}))


def test_unknown_key_is_rejected(verifier, keypair):
    stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(InvalidAccessToken):
        verifier.verify(issue(stranger))


def test_unknown_key_identifier_is_rejected(verifier, keypair):
    with pytest.raises(InvalidAccessToken):
        verifier.verify(issue(keypair[0], header={"kid": "nonexistent"}))


@pytest.mark.parametrize("header", [
    {"alg": "HS256"},
    {"kid": ""},
    {"crit": ["custom"]},
    {"jku": "https://attacker.invalid/keys"},
    {"x5u": "https://attacker.invalid/cert"},
])
def test_untrusted_or_unsupported_headers_rejected(verifier, keypair, header):
    private = keypair[0]
    if header.get("alg") == "HS256":
        token = jwt.encode({"sub": SUBJECT}, "x" * 40, algorithm="HS256", headers={"typ": "at+jwt", "kid": "test-rsa-key"})
    else:
        token = issue(private, header=header)
    with pytest.raises(InvalidAccessToken):
        verifier.verify(token)


def test_unsecured_token_is_rejected(verifier):
    token = jwt.encode({"sub": SUBJECT}, key="", algorithm="none", headers={"typ": "at+jwt", "kid": "test-rsa-key"})
    with pytest.raises(InvalidAccessToken):
        verifier.verify(token)


def test_malformed_and_oversized_tokens_are_rejected(verifier):
    for token in ("junk", "", "a" * 16_385):
        with pytest.raises(InvalidAccessToken):
            verifier.verify(token)


@pytest.mark.parametrize("url", [
    "http://login.example.test/keys",
    "https://user:password@login.example.test/keys",
    "https://login.example.test/keys#fragment",
    "not-a-url",
])
def test_untrusted_jwks_configuration_is_rejected(url):
    with pytest.raises(AuthenticationConfigurationError):
        OIDCResourceConfiguration(issuer=ISSUER, audience=AUDIENCE, jwks_uri=url)


def test_missing_environment_configuration_fails_closed():
    with pytest.raises(AuthenticationConfigurationError):
        OIDCResourceConfiguration.from_environment({})


def test_environment_configuration_is_explicit():
    config = OIDCResourceConfiguration.from_environment({
        "TIMEWISE_OIDC_ISSUER": ISSUER,
        "TIMEWISE_OIDC_AUDIENCE": AUDIENCE,
        "TIMEWISE_OIDC_JWKS_URI": JWKS,
    })
    assert config.issuer == ISSUER
    assert config.audience == AUDIENCE
    assert config.jwks_uri == JWKS
