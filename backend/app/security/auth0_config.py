"""Auth0 tenant configuration helpers.

The generic OIDC verifier in :mod:`app.security.oidc_tokens` is
provider-neutral. It only needs an issuer, an audience and a JWKS URI.
This module is a thin layer on top of it that knows the shape of an
Auth0 tenant: its issuer URL carries a trailing slash, the JWKS URL is
always ``{issuer}.well-known/jwks.json``, and the access token profile
must be set to RFC 9068 for ``typ: at+jwt`` to be issued.

Nothing here contacts Auth0 at import time. Validation runs eagerly on
construction so misconfigured deployments fail fast at startup rather
than returning 503 on the first authenticated request.
"""

import os
from dataclasses import dataclass
from typing import Mapping
from urllib.parse import urlsplit

from app.security.oidc_tokens import (
    AuthenticationConfigurationError,
    OIDCResourceConfiguration,
)


AUTH0_ISSUER_HOST_SUFFIX = ".auth0.com"


@dataclass(frozen=True)
class Auth0TenantConfiguration:
    """Operator-supplied Auth0 tenant settings.

    ``issuer`` is the Auth0 tenant URL with a trailing slash, for
    example ``https://timewise-prod.us.auth0.com/``. ``audience`` is
    the API Identifier configured for the TimeWise backend API.
    """

    issuer: str
    audience: str

    def __post_init__(self) -> None:
        if not self.issuer or self.issuer != self.issuer.strip():
            raise AuthenticationConfigurationError(
                "Auth0 issuer must be configured."
            )
        if not self.issuer.endswith("/"):
            raise AuthenticationConfigurationError(
                "Auth0 issuer must end with a trailing slash."
            )

        parsed = urlsplit(self.issuer)
        if parsed.scheme != "https" or not parsed.hostname:
            raise AuthenticationConfigurationError(
                "Auth0 issuer must be an HTTPS URL."
            )
        if not parsed.hostname.endswith(AUTH0_ISSUER_HOST_SUFFIX):
            raise AuthenticationConfigurationError(
                "Auth0 issuer host must end with '.auth0.com'."
            )

        if not self.audience or self.audience != self.audience.strip():
            raise AuthenticationConfigurationError(
                "Auth0 API audience must be configured."
            )

    @property
    def jwks_uri(self) -> str:
        """The Auth0 tenant's JWKS endpoint, derived from the issuer."""
        return f"{self.issuer}.well-known/jwks.json"

    def to_resource_configuration(self) -> OIDCResourceConfiguration:
        """Adapt to the generic verifier's resource configuration."""
        return OIDCResourceConfiguration(
            issuer=self.issuer,
            audience=self.audience,
            jwks_uri=self.jwks_uri,
        )

    @classmethod
    def from_environment(
        cls, environ: Mapping[str, str] | None = None,
    ) -> "Auth0TenantConfiguration":
        env = os.environ if environ is None else environ
        return cls(
            issuer=env.get("TIMEWISE_OIDC_ISSUER", ""),
            audience=env.get("TIMEWISE_OIDC_AUDIENCE", ""),
        )
