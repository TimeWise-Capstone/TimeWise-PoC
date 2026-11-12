"""Strict OAuth JWT access-token verifier; no student mapping yet.

This component deliberately does not authenticate TimeWise API requests by
itself. S24 will integrate it only after trusted issuer+subject -> student
UUID mapping has been implemented and verified.

Supports RFC 9068-style JWT access tokens (``typ=at+jwt``). Providers using
non-profile formats (such as Cognito's default client_id/token_use claims)
need an explicit audited adapter instead of weakening token checks globally.
"""

import os
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import urlsplit

import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientError, PyJWTError


ALGORITHM = "RS256"  # Fixed by trusted application code, never taken from JWT.
ACCESS_TOKEN_TYPES = frozenset({"at+jwt", "application/at+jwt"})
MAX_TOKEN_LENGTH = 16_384
MAX_KID_LENGTH = 128


class AuthenticationConfigurationError(ValueError):
    """An administrator's OIDC configuration is missing or invalid."""


class InvalidAccessToken(ValueError):
    """The bearer token was not a trusted access token for this API."""


def _https_endpoint(name: str, value: str, *, issuer: bool) -> str:
    if not value or value != value.strip():
        raise AuthenticationConfigurationError(f"{name} must be configured.")
    try:
        parsed = urlsplit(value)
        port = parsed.port  # Validate malformed port without exposing URL.
    except ValueError as exc:
        raise AuthenticationConfigurationError(f"{name} is invalid.") from exc
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or (issuer and parsed.query)
        or port == 0
    ):
        raise AuthenticationConfigurationError(f"{name} must be a trusted HTTPS URL.")
    return value


@dataclass(frozen=True)
class OIDCResourceConfiguration:
    """Operator-controlled trusted issuer, API audience and JWKS URI."""

    issuer: str
    audience: str
    jwks_uri: str

    def __post_init__(self) -> None:
        _https_endpoint("OIDC issuer", self.issuer, issuer=True)
        _https_endpoint("OIDC JWKS URI", self.jwks_uri, issuer=False)
        if not self.audience or self.audience != self.audience.strip():
            raise AuthenticationConfigurationError("OIDC audience must be configured.")

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None,
    ) -> "OIDCResourceConfiguration":
        env = os.environ if environ is None else environ
        return cls(
            issuer=env.get("TIMEWISE_OIDC_ISSUER", ""),
            audience=env.get("TIMEWISE_OIDC_AUDIENCE", ""),
            jwks_uri=env.get("TIMEWISE_OIDC_JWKS_URI", ""),
        )


@dataclass(frozen=True)
class VerifiedAccessToken:
    """Only verified identity attributes; never an internal TimeWise UUID."""

    issuer: str
    subject: str


class OIDCAccessTokenVerifier:
    """Validate signed, audience-bound access tokens via a cached JWKS.

    The JWKS endpoint comes only from trusted server configuration, never
    a token header (jku/x5u), and the permitted signature algorithm is fixed.
    Instantiate once per backend application for JWKS cache reuse.
    """

    def __init__(
        self,
        configuration: OIDCResourceConfiguration,
        *,
        jwks_client: PyJWKClient | None = None,
    ) -> None:
        self.configuration = configuration
        self._jwks_client = jwks_client or PyJWKClient(
            configuration.jwks_uri,
            cache_jwk_set=True,
            cache_keys=False,
            lifespan=300,
            timeout=3,
        )

    def verify(self, token: str) -> VerifiedAccessToken:
        """Verify RS256 signature and strict OAuth access-token claims."""
        if not isinstance(token, str) or not token or len(token) > MAX_TOKEN_LENGTH:
            raise InvalidAccessToken("Invalid bearer token.")

        try:
            header = jwt.get_unverified_header(token)
            if header.get("alg") != ALGORITHM:
                raise InvalidAccessToken("Invalid bearer token.")
            typ = header.get("typ")
            if not isinstance(typ, str) or typ.lower() not in ACCESS_TOKEN_TYPES:
                raise InvalidAccessToken("Invalid bearer token.")
            kid = header.get("kid")
            if not isinstance(kid, str) or not 0 < len(kid) <= MAX_KID_LENGTH:
                raise InvalidAccessToken("Invalid bearer token.")
            if any(key in header for key in ("crit", "jku", "x5u")):
                raise InvalidAccessToken("Invalid bearer token.")

            signing_key = self._jwks_client.get_signing_key_from_jwt(token)
            claims = jwt.decode(
                token,
                key=signing_key.key,
                algorithms=[ALGORITHM],
                audience=self.configuration.audience,
                issuer=self.configuration.issuer,
                leeway=30,
                options={"require": ["iss", "sub", "aud", "exp", "iat"]},
            )
            subject = claims.get("sub")
            if not isinstance(subject, str) or not subject.strip():
                raise InvalidAccessToken("Invalid bearer token.")
        except (PyJWTError, PyJWKClientError, ValueError, TimeoutError, OSError) as exc:
            raise InvalidAccessToken("Invalid bearer token.") from exc

        return VerifiedAccessToken(
            issuer=self.configuration.issuer,
            subject=subject,
        )
