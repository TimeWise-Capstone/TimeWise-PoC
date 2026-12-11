"""Authenticated, bounded-lifetime FA2 recovery proposal references.

Tokens authenticate server-issued proposal claims using HMAC-SHA256.
They are not encrypted and must not contain raw academic evidence.

Successful verification does not establish database freshness, current
revision eligibility, scheduling feasibility, or acceptance authorization.

The caller must supply trusted server time and authenticated identity.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import hmac
import json
import re
from uuid import UUID

from app.application.planning import recovery_fingerprint
from app.application.planning import recovery_proposal_fingerprint


TOKEN_SCHEMA_VERSION = 2
TOKEN_PURPOSE = "timewise.fa2.recovery.acceptance"
TOKEN_PREFIX = "twra1"

TOKEN_LIFETIME_SECONDS = 300
CONFIRMATION_SAFETY_SECONDS = 60
MINIMUM_KEY_BYTES = 32
MAX_TOKEN_LENGTH = 4096

_FINGERPRINT_PATTERN = re.compile(r"[0-9a-f]{64}")
_BASE64_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


class RecoveryProposalTokenError(ValueError):
    """A proposal token cannot be authenticated or used."""


def _utc(value: datetime) -> datetime:
    if (
        not isinstance(value, datetime)
        or value.tzinfo is None
        or value.utcoffset() is None
    ):
        raise ValueError("Timezone-aware server time is required.")

    return value.astimezone(timezone.utc)


def confirmation_scheduling_floor(
    evaluated_at: datetime,
) -> datetime:
    """Earliest new session after the confirmation window."""
    return _utc(evaluated_at) + timedelta(
        seconds=TOKEN_LIFETIME_SECONDS + CONFIRMATION_SAFETY_SECONDS
    )


def _timestamp(value: datetime) -> str:
    return _utc(value).isoformat(timespec="microseconds")


def _parse_timestamp(value: str) -> datetime:
    if type(value) is not str:
        raise ValueError("Invalid timestamp.")

    parsed = _utc(datetime.fromisoformat(value))

    if _timestamp(parsed) != value:
        raise ValueError("Noncanonical timestamp.")

    return parsed


def _parse_uuid(value: str) -> UUID:
    if type(value) is not str:
        raise ValueError("Invalid UUID.")

    parsed = UUID(value)

    if str(parsed) != value:
        raise ValueError("Noncanonical UUID.")

    return parsed


def _encode_segment(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(
        b"="
    ).decode("ascii")


def _decode_segment(value: str) -> bytes:
    if not _BASE64_PATTERN.fullmatch(value):
        raise ValueError("Invalid token encoding.")

    padding = "=" * (-len(value) % 4)

    decoded = base64.b64decode(
        value + padding,
        altchars=b"-_",
        validate=True,
    )

    if _encode_segment(decoded) != value:
        raise ValueError("Noncanonical token encoding.")

    return decoded


def _canonical_json(document: dict) -> bytes:
    return json.dumps(
        document,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class RecoveryProposalBinding:
    """Material claims binding one computed recovery proposal."""

    student_id: UUID
    plan_id: UUID
    source_revision_id: UUID
    source_revision_number: int
    proposal_id: UUID
    evidence_fingerprint: str
    proposal_fingerprint: str
    evaluated_at: datetime
    max_block_minutes: int
    status: str
    scheduling_not_before: datetime | None = None

    def __post_init__(self) -> None:
        for value in (
            self.student_id,
            self.plan_id,
            self.source_revision_id,
            self.proposal_id,
        ):
            if not isinstance(value, UUID):
                raise ValueError("Proposal identities must be UUIDs.")

        if self.proposal_id == self.plan_id:
            raise ValueError(
                "Proposal identity must differ from saved plan identity."
            )

        for value in (
            self.source_revision_number,
            self.max_block_minutes,
        ):
            if type(value) is not int or value <= 0:
                raise ValueError(
                    "Revision and block duration must be positive integers."
                )

        for value in (
            self.evidence_fingerprint,
            self.proposal_fingerprint,
        ):
            if (
                type(value) is not str
                or not _FINGERPRINT_PATTERN.fullmatch(value)
            ):
                raise ValueError("Invalid proposal fingerprint.")

        if (
            type(self.status) is not str
            or self.status not in ("ready", "partial")
        ):
            raise ValueError(
                "Only ready or partial proposals can be token-bound."
            )

        object.__setattr__(
            self,
            "evaluated_at",
            _utc(self.evaluated_at),
        )

        if self.scheduling_not_before is not None:
            floor = _utc(self.scheduling_not_before)

            if floor != confirmation_scheduling_floor(
                self.evaluated_at
            ):
                raise ValueError("Invalid confirmation scheduling floor.")

            object.__setattr__(
                self, "scheduling_not_before", floor
            )


@dataclass(frozen=True, slots=True)
class RecoveryProposalTokenClaims:
    binding: RecoveryProposalBinding
    issued_at: datetime
    expires_at: datetime

    def __post_init__(self) -> None:
        if type(self.binding) is not RecoveryProposalBinding:
            raise ValueError("Invalid recovery proposal binding.")

        issued_at = _utc(self.issued_at)
        expires_at = _utc(self.expires_at)

        if self.binding.evaluated_at > issued_at:
            raise ValueError("Future evaluation time is not allowed.")

        if (
            self.binding.scheduling_not_before is not None
            and issued_at != self.binding.evaluated_at
        ):
            raise ValueError("Invalid confirmation time anchor.")

        if expires_at != issued_at + timedelta(
            seconds=TOKEN_LIFETIME_SECONDS
        ):
            raise ValueError("Invalid proposal token lifetime.")

        object.__setattr__(self, "issued_at", issued_at)
        object.__setattr__(self, "expires_at", expires_at)


def _document(claims: RecoveryProposalTokenClaims) -> dict:
    binding = claims.binding

    return {
        "purpose": TOKEN_PURPOSE,
        "schema_version": TOKEN_SCHEMA_VERSION,
        "recovery_policy_version": (
            recovery_fingerprint.RECOVERY_POLICY_VERSION
        ),
        "evidence_schema_version": (
            recovery_fingerprint.EVIDENCE_FINGERPRINT_SCHEMA_VERSION
        ),
        "proposal_schema_version": (
            recovery_proposal_fingerprint.PROPOSAL_FINGERPRINT_SCHEMA_VERSION
        ),
        "student_id": str(binding.student_id),
        "plan_id": str(binding.plan_id),
        "source_revision_id": str(binding.source_revision_id),
        "source_revision_number": binding.source_revision_number,
        "proposal_id": str(binding.proposal_id),
        "evidence_fingerprint": binding.evidence_fingerprint,
        "proposal_fingerprint": binding.proposal_fingerprint,
        "evaluated_at": _timestamp(binding.evaluated_at),
        "max_block_minutes": binding.max_block_minutes,
        "scheduling_not_before": (
            None if binding.scheduling_not_before is None
            else _timestamp(binding.scheduling_not_before)
        ),
        "status": binding.status,
        "issued_at": _timestamp(claims.issued_at),
        "expires_at": _timestamp(claims.expires_at),
    }


def _claims_from_document(document: dict) -> RecoveryProposalTokenClaims:
    if type(document) is not dict:
        raise ValueError("Invalid token document.")

    binding = RecoveryProposalBinding(
        student_id=_parse_uuid(document["student_id"]),
        plan_id=_parse_uuid(document["plan_id"]),
        source_revision_id=_parse_uuid(
            document["source_revision_id"]
        ),
        source_revision_number=document["source_revision_number"],
        proposal_id=_parse_uuid(document["proposal_id"]),
        evidence_fingerprint=document["evidence_fingerprint"],
        proposal_fingerprint=document["proposal_fingerprint"],
        evaluated_at=_parse_timestamp(document["evaluated_at"]),
        max_block_minutes=document["max_block_minutes"],
        status=document["status"],
        scheduling_not_before=(
            None if document["scheduling_not_before"] is None
            else _parse_timestamp(document["scheduling_not_before"])
        ),
    )

    return RecoveryProposalTokenClaims(
        binding=binding,
        issued_at=_parse_timestamp(document["issued_at"]),
        expires_at=_parse_timestamp(document["expires_at"]),
    )


class RecoveryProposalTokenCodec:
    """Sign and authenticate recovery proposal references.

    No default signing key is provided. Production key loading is the
    responsibility of the application configuration layer.
    """

    __slots__ = ("_key",)

    def __init__(self, signing_key: bytes):
        if (
            type(signing_key) is not bytes
            or len(signing_key) < MINIMUM_KEY_BYTES
        ):
            raise ValueError(
                "A signing key of at least 32 bytes is required."
            )

        self._key = signing_key

    def __repr__(self) -> str:
        return "RecoveryProposalTokenCodec(<redacted>)"

    def issue(
        self,
        binding: RecoveryProposalBinding,
        *,
        now: datetime,
    ) -> str:
        """Issue a token from trusted, server-constructed claims."""

        issued_at = _utc(now)

        claims = RecoveryProposalTokenClaims(
            binding=binding,
            issued_at=issued_at,
            expires_at=issued_at + timedelta(
                seconds=TOKEN_LIFETIME_SECONDS
            ),
        )

        payload = _encode_segment(
            _canonical_json(_document(claims))
        )

        signing_input = f"{TOKEN_PREFIX}.{payload}".encode("ascii")

        signature = _encode_segment(
            hmac.digest(
                self._key,
                signing_input,
                "sha256",
            )
        )

        token = f"{TOKEN_PREFIX}.{payload}.{signature}"

        if len(token) > MAX_TOKEN_LENGTH:
            raise ValueError("Proposal token exceeds maximum size.")

        return token

    def verify(
        self,
        token: str,
        *,
        student_id: UUID,
        source_revision_id: UUID,
        now: datetime,
    ) -> RecoveryProposalTokenClaims:
        """Authenticate a token and enforce identity and time bounds.

        The token is authenticated before its JSON claims are parsed.
        Untrusted contents are never included in error messages.

        This method does not consume a token or implement acceptance
        receipts. Replay-safe persistence belongs to a later service.
        """

        trusted_now = _utc(now)

        if (
            not isinstance(student_id, UUID)
            or not isinstance(source_revision_id, UUID)
        ):
            raise ValueError(
                "Authenticated student and revision identities are required."
            )

        try:
            if (
                type(token) is not str
                or not token
                or len(token) > MAX_TOKEN_LENGTH
            ):
                raise ValueError("Invalid token length.")

            prefix, payload, signature = token.split(".")

            if prefix != TOKEN_PREFIX:
                raise ValueError("Invalid token prefix.")

            if not _BASE64_PATTERN.fullmatch(payload):
                raise ValueError("Invalid payload encoding.")

            received_signature = _decode_segment(signature)

            if len(received_signature) != 32:
                raise ValueError("Invalid signature length.")

            signing_input = f"{prefix}.{payload}".encode("ascii")

            expected_signature = hmac.digest(
                self._key,
                signing_input,
                "sha256",
            )

            if not hmac.compare_digest(
                received_signature,
                expected_signature,
            ):
                raise ValueError("Signature verification failed.")

            # Only authenticated payloads reach JSON parsing.
            raw_payload = _decode_segment(payload)

            document = json.loads(
                raw_payload.decode("utf-8")
            )

            claims = _claims_from_document(document)

            # Exact canonical reconstruction rejects unknown claims,
            # duplicate keys, unsupported versions and ambiguous types.
            expected_payload = _canonical_json(
                _document(claims)
            )

            if raw_payload != expected_payload:
                raise ValueError(
                    "Noncanonical or incompatible token claims."
                )

            if claims.binding.student_id != student_id:
                raise ValueError("Student identity mismatch.")

            if claims.binding.source_revision_id != source_revision_id:
                raise ValueError("Revision identity mismatch.")

            # No clock-skew allowance is introduced in this version.
            if not (
                claims.issued_at
                <= trusted_now
                < claims.expires_at
            ):
                raise ValueError(
                    "Token is outside its validity interval."
                )

            return claims

        except (
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
            UnicodeError,
            RecursionError,
        ):
            raise RecoveryProposalTokenError(
                "Invalid or expired recovery proposal token."
            ) from None
