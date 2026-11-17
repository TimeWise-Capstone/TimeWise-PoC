"""One cached, operator-configured access-token verifier per FastAPI application."""

from threading import Lock

from app.security.oidc_tokens import (
    OIDCAccessTokenVerifier,
    OIDCResourceConfiguration,
)


class OIDCVerifierManager:
    """Lazily initialize trusted JWKS validation; no database or network at startup."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._verifier: OIDCAccessTokenVerifier | None = None

    def get_verifier(self) -> OIDCAccessTokenVerifier:
        with self._lock:
            if self._verifier is None:
                self._verifier = OIDCAccessTokenVerifier(
                    OIDCResourceConfiguration.from_environment()
                )
            return self._verifier
