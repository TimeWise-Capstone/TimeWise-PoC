"""Verify authenticated recovery tokens without databases or HTTP."""

import base64
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import hmac
import json
from uuid import UUID

import pytest

from app.application.planning import recovery_fingerprint
from app.application.planning import recovery_proposal_fingerprint
from app.application.planning.recovery_proposal_token import (
    MAX_TOKEN_LENGTH,
    TOKEN_LIFETIME_SECONDS,
    RecoveryProposalBinding,
    RecoveryProposalTokenCodec,
    RecoveryProposalTokenError,
)


# Synthetic fixture keys only. Never use these in deployment.
KEY = bytes(range(32))
OTHER_KEY = bytes(reversed(range(32)))

NOW = datetime(
    2026, 11, 25, 4, 30,
    tzinfo=timezone.utc,
)

STUDENT = UUID(int=1)
PLAN = UUID(int=2)
REVISION = UUID(int=3)
PROPOSAL = UUID(int=4)


@pytest.fixture
def binding():
    return RecoveryProposalBinding(
        student_id=STUDENT,
        plan_id=PLAN,
        source_revision_id=REVISION,
        source_revision_number=2,
        proposal_id=PROPOSAL,
        evidence_fingerprint="a" * 64,
        proposal_fingerprint="b" * 64,
        evaluated_at=NOW - timedelta(seconds=10),
        max_block_minutes=60,
        status="ready",
    )


@pytest.fixture
def codec():
    return RecoveryProposalTokenCodec(KEY)


def verify(codec, token, *, now=NOW, student=STUDENT, revision=REVISION):
    return codec.verify(
        token,
        student_id=student,
        source_revision_id=revision,
        now=now,
    )


def encode_segment(data):
    return base64.urlsafe_b64encode(data).rstrip(
        b"="
    ).decode("ascii")


def decode_segment(segment):
    return base64.urlsafe_b64decode(
        segment + "=" * (-len(segment) % 4)
    )


def read_document(token):
    return json.loads(
        decode_segment(token.split(".")[1])
    )


def signed_payload(raw):
    """Produce authenticated malformed fixtures using a test key."""

    payload = encode_segment(raw)
    message = f"twra1.{payload}".encode("ascii")

    signature = encode_segment(
        hmac.digest(KEY, message, "sha256")
    )

    return f"twra1.{payload}.{signature}"


def signed_document(document):
    return signed_payload(
        json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
            allow_nan=False,
        ).encode("utf-8")
    )


@pytest.mark.parametrize("status", ["ready", "partial"])
def test_issue_and_verify_round_trip(codec, binding, status):
    expected = replace(binding, status=status)

    token = codec.issue(expected, now=NOW)
    claims = verify(codec, token)

    assert claims.binding == expected
    assert claims.issued_at == NOW
    assert claims.expires_at == (
        NOW + timedelta(seconds=TOKEN_LIFETIME_SECONDS)
    )


def test_same_claims_and_time_issue_same_token(codec, binding):
    assert codec.issue(binding, now=NOW) == codec.issue(
        binding, now=NOW
    )


def test_token_has_exact_claim_inventory(codec, binding):
    document = read_document(
        codec.issue(binding, now=NOW)
    )

    assert set(document) == {
        "purpose",
        "schema_version",
        "recovery_policy_version",
        "evidence_schema_version",
        "proposal_schema_version",
        "student_id",
        "plan_id",
        "source_revision_id",
        "source_revision_number",
        "proposal_id",
        "evidence_fingerprint",
        "proposal_fingerprint",
        "evaluated_at",
        "max_block_minutes",
        "scheduling_not_before",
        "status",
        "issued_at",
        "expires_at",
    }

    assert document["purpose"] == (
        "timewise.fa2.recovery.acceptance"
    )

    assert document["schema_version"] == 2
    assert document["student_id"] == str(STUDENT)
    assert document["plan_id"] == str(PLAN)
    assert document["source_revision_id"] == str(REVISION)
    assert document["proposal_id"] == str(PROPOSAL)
    assert document["source_revision_number"] == 2

    assert document["evidence_fingerprint"] == "a" * 64
    assert document["proposal_fingerprint"] == "b" * 64

    assert document["evaluated_at"] == (
        "2026-11-25T04:29:50.000000+00:00"
    )

    assert document["max_block_minutes"] == 60
    assert document["status"] == "ready"

    assert document["issued_at"] == (
        "2026-11-25T04:30:00.000000+00:00"
    )

    assert document["expires_at"] == (
        "2026-11-25T04:35:00.000000+00:00"
    )


def test_wrong_signing_key_is_rejected(codec, binding):
    token = codec.issue(binding, now=NOW)

    wrong_codec = RecoveryProposalTokenCodec(OTHER_KEY)

    with pytest.raises(RecoveryProposalTokenError):
        verify(wrong_codec, token)


@pytest.mark.parametrize(
    "student,revision",
    [
        (UUID(int=99), REVISION),
        (STUDENT, UUID(int=99)),
    ],
)
def test_identity_binding_is_enforced(
    codec, binding, student, revision
):
    token = codec.issue(binding, now=NOW)

    with pytest.raises(RecoveryProposalTokenError):
        verify(
            codec,
            token,
            student=student,
            revision=revision,
        )


@pytest.mark.parametrize(
    "offset",
    [
        timedelta(microseconds=-1),
        timedelta(seconds=TOKEN_LIFETIME_SECONDS),
        timedelta(seconds=TOKEN_LIFETIME_SECONDS + 1),
    ],
)
def test_invalid_time_bounds_are_rejected(
    codec, binding, offset
):
    token = codec.issue(binding, now=NOW)

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, token, now=NOW + offset)


def test_token_is_valid_immediately_before_expiry(codec, binding):
    token = codec.issue(binding, now=NOW)

    claims = verify(
        codec,
        token,
        now=NOW + timedelta(
            seconds=TOKEN_LIFETIME_SECONDS,
            microseconds=-1,
        ),
    )

    assert claims.binding == binding


def test_payload_tampering_is_rejected(codec, binding):
    token = codec.issue(binding, now=NOW)

    prefix, payload, signature = token.split(".")

    document = read_document(token)
    document["max_block_minutes"] = 120

    changed_payload = encode_segment(
        json.dumps(
            document,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )

    tampered = (
        f"{prefix}.{changed_payload}.{signature}"
    )

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, tampered)


def test_signature_tampering_is_rejected(codec, binding):
    token = codec.issue(binding, now=NOW)

    prefix, payload, signature = token.split(".")

    raw = bytearray(decode_segment(signature))
    raw[0] ^= 1

    tampered = (
        f"{prefix}.{payload}.{encode_segment(bytes(raw))}"
    )

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, tampered)


@pytest.mark.parametrize(
    "token",
    [
        "",
        "wrong.payload.signature",
        "twra1.payload",
        "twra1.bad*payload.signature",
        "x" * (MAX_TOKEN_LENGTH + 1),
        "twra1.payload.signature=",
    ],
)
def test_malformed_tokens_are_rejected(codec, token):
    with pytest.raises(
        RecoveryProposalTokenError,
        match="Invalid or expired recovery proposal token",
    ):
        verify(codec, token)


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "needs_review"),
        ("evidence_fingerprint", "A" * 64),
        ("proposal_fingerprint", "invalid"),
        ("source_revision_number", 0),
        ("max_block_minutes", True),
        ("max_block_minutes", 0),
        ("evaluated_at", datetime(2026, 11, 25, 4)),
        ("proposal_id", PLAN),
    ],
)
def test_invalid_binding_is_rejected(binding, field, value):
    with pytest.raises(ValueError):
        replace(binding, **{field: value})


def test_future_evaluation_cannot_be_issued(codec, binding):
    future = replace(
        binding,
        evaluated_at=NOW + timedelta(seconds=1),
    )

    with pytest.raises(
        ValueError,
        match="Future evaluation time",
    ):
        codec.issue(future, now=NOW)


@pytest.mark.parametrize("key", [b"short", "x" * 32])
def test_invalid_signing_keys_are_rejected(key):
    with pytest.raises(ValueError):
        RecoveryProposalTokenCodec(key)


def test_codec_repr_redacts_signing_key(codec):
    assert repr(codec) == (
        "RecoveryProposalTokenCodec(<redacted>)"
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("purpose", "unrelated.workflow"),
        ("schema_version", 1),
        ("schema_version", True),
        ("recovery_policy_version", 999),
        ("evidence_schema_version", 999),
        ("proposal_schema_version", 999),
        ("unexpected_claim", "value"),
        ("expires_at", "2026-11-25T05:30:00.000000+00:00"),
        ("status", "needs_review"),
    ],
)
def test_authenticated_but_invalid_claims_are_rejected(
    codec, binding, field, value
):
    document = read_document(
        codec.issue(binding, now=NOW)
    )

    document[field] = value

    token = signed_document(document)

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, token)


def test_missing_claim_is_rejected(codec, binding):
    document = read_document(
        codec.issue(binding, now=NOW)
    )

    del document["proposal_fingerprint"]

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, signed_document(document))


def test_noncanonical_json_is_rejected(codec, binding):
    document = read_document(
        codec.issue(binding, now=NOW)
    )

    raw = json.dumps(
        document,
        indent=2,
        sort_keys=True,
    ).encode("utf-8")

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, signed_payload(raw))


def test_duplicate_json_claim_is_rejected(codec, binding):
    token = codec.issue(binding, now=NOW)

    raw = decode_segment(token.split(".")[1])

    duplicate = (
        b'{"schema_version":1,' + raw[1:]
    )

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, signed_payload(duplicate))


def test_signed_invalid_json_is_rejected(codec):
    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, signed_payload(b"{invalid"))


def test_noncanonical_signature_encoding_is_rejected(codec, binding):
    token = codec.issue(binding, now=NOW)

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, token + "=")


def test_equivalent_timezone_offsets_are_canonical(codec, binding):
    offset = timezone(timedelta(hours=-5))

    equivalent = replace(
        binding,
        evaluated_at=binding.evaluated_at.astimezone(offset),
    )

    assert codec.issue(
        equivalent,
        now=NOW.astimezone(offset),
    ) == codec.issue(binding, now=NOW)


def test_naive_server_time_is_rejected(codec, binding):
    naive = NOW.replace(tzinfo=None)

    with pytest.raises(ValueError):
        codec.issue(binding, now=naive)

    token = codec.issue(binding, now=NOW)

    with pytest.raises(ValueError):
        verify(codec, token, now=naive)


@pytest.mark.parametrize(
    "module,constant",
    [
        (
            recovery_fingerprint,
            "RECOVERY_POLICY_VERSION",
        ),
        (
            recovery_fingerprint,
            "EVIDENCE_FINGERPRINT_SCHEMA_VERSION",
        ),
        (
            recovery_proposal_fingerprint,
            "PROPOSAL_FINGERPRINT_SCHEMA_VERSION",
        ),
    ],
)
def test_previously_issued_token_rejects_incompatible_versions(
    codec, binding, monkeypatch, module, constant
):
    token = codec.issue(binding, now=NOW)

    monkeypatch.setattr(
        module,
        constant,
        getattr(module, constant) + 1,
    )

    with pytest.raises(RecoveryProposalTokenError):
        verify(codec, token)


@pytest.mark.parametrize(
    "field",
    [
        "evidence_fingerprint",
        "proposal_fingerprint",
    ],
)
def test_both_fingerprints_are_cryptographically_bound(
    codec, binding, field
):
    original_token = codec.issue(binding, now=NOW)

    changed = replace(binding, **{field: "c" * 64})

    changed_token = codec.issue(changed, now=NOW)

    assert original_token != changed_token
    assert verify(codec, changed_token).binding == changed

    prefix, payload, signature = original_token.split(".")
    changed_payload = changed_token.split(".")[1]

    with pytest.raises(RecoveryProposalTokenError):
        verify(
            codec,
            f"{prefix}.{changed_payload}.{signature}",
        )


def test_error_does_not_echo_untrusted_token(codec):
    supplied = "untrusted-sensitive-token-value"

    with pytest.raises(RecoveryProposalTokenError) as error:
        verify(codec, supplied)

    assert supplied not in str(error.value)
