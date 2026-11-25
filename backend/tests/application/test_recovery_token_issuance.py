"""Verify configuration and issuance using real recovery proposals."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.application.planning.recovery_evidence import (
    RecoveryGenerationEvidence,
)
from app.application.planning.recovery_fingerprint import (
    fingerprint_recovery_evidence,
)
from app.application.planning.recovery_orchestration import (
    CollectedRecoveryEvidence,
    RecoveryPreview,
)
from app.application.planning.recovery_proposal_fingerprint import (
    fingerprint_recovery_proposal,
)
from app.application.planning.recovery_proposal_token import (
    RecoveryProposalTokenCodec,
    TOKEN_LIFETIME_SECONDS,
)
from app.application.planning.recovery_token_issuance import (
    RecoveryTokenIssuanceError,
    issue_recovery_preview_token,
)
from app.application.planning.recovery_workflow import (
    RecoveryProposalStatus,
    generate_recovery_proposal,
)
from app.application.ports.scheduling_inputs_repository import (
    SchedulingSnapshot,
)
from app.domain.planning.academic_task import AcademicTask
from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.study_allocator import TaskAllocation
from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.study_session_report import (
    StudySessionOutcome,
    StudySessionReport,
)
from app.domain.planning.time_interval import TimeInterval
from app.security.recovery_token_config import (
    RECOVERY_SIGNING_KEY_ENV,
    RecoveryTokenConfigurationError,
    load_recovery_token_codec,
)


# Synthetic fixtures only. Never use this key in deployment.
KEY = bytes(range(32))
KEY_HEX = KEY.hex()

STUDENT = UUID(int=1)
PLAN = UUID(int=2)
REVISION = UUID(int=3)
PROPOSAL = UUID(int=4)


def uid(value):
    return UUID(int=value)


def at(hour):
    return datetime(
        2026, 11, 24, hour, tzinfo=timezone.utc
    )


NOW = at(12) + timedelta(minutes=1)


def make_preview(outcome="ready"):
    first = AcademicTask(
        id=uid(10),
        course_id=uid(20),
        title="Architecture review",
        due_at=at(22),
        weight_percent=Decimal("40.00"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=4,
    )

    second = AcademicTask(
        id=uid(11),
        course_id=uid(21),
        title="Research assignment",
        due_at=at(23),
        weight_percent=Decimal("25.00"),
        estimated_effort_minutes=120,
        remaining_effort_minutes=120,
        difficulty=3,
    )

    past = StudyBlock(
        id=uid(30),
        student_id=STUDENT,
        task_id=first.id,
        interval=TimeInterval(at(8), at(9)),
    )

    future = StudyBlock(
        id=uid(31),
        student_id=STUDENT,
        task_id=second.id,
        interval=TimeInterval(at(15), at(16)),
    )

    source_plan = StudyPlan(
        id=PLAN,
        student_id=STUDENT,
        blocks=(past, future),
    )

    reports = (
        StudySessionReport(
            student_id=STUDENT,
            plan_id=PLAN,
            block_id=past.id,
            outcome=StudySessionOutcome.PARTIALLY_COMPLETED,
            planned_minutes=60,
            completed_minutes=30,
            reported_at=at(10),
        ),
    )

    if outcome == "needs_review":
        reports = ()

    interval = (
        TimeInterval(at(15), at(17))
        if outcome == "partial"
        else TimeInterval(at(13), at(20))
    )

    availability = (
        AvailabilityWindow(
            id=uid(40),
            student_id=STUDENT,
            interval=interval,
        ),
    )

    generation = RecoveryGenerationEvidence(
        evaluated_at=at(7),
        allocations=(
            TaskAllocation(first.id, 60, 60),
            TaskAllocation(second.id, 60, 60),
        ),
    )

    inputs = SchedulingSnapshot(
        tasks=(first, second),
        availability=availability,
        commitments=(),
    )

    evidence = CollectedRecoveryEvidence(
        student_id=STUDENT,
        current_plan_id=PLAN,
        source_revision_id=REVISION,
        source_revision_number=2,
        source_plan=source_plan,
        generation=generation,
        current_inputs=inputs,
        reports=reports,
        evaluated_at=at(12),
        max_block_minutes=60,
    )

    proposal = generate_recovery_proposal(
        student_id=STUDENT,
        source_plan=source_plan,
        proposal_id=PROPOSAL,
        tasks=inputs.tasks,
        reports=reports,
        generation_allocations=generation.allocations,
        availability=inputs.availability,
        commitments=inputs.commitments,
        evaluated_at=evidence.evaluated_at,
        max_block_minutes=evidence.max_block_minutes,
    )

    assert proposal.status.value == outcome

    return RecoveryPreview(
        source_revision_id=REVISION,
        source_plan_id=PLAN,
        source_revision_number=2,
        status=proposal.status,
        proposal=proposal,
        review_reasons=proposal.review_reasons,
        evidence=evidence,
    )


def issue(preview, *, codec, now=NOW,
          student_id=STUDENT, revision_id=REVISION):
    return issue_recovery_preview_token(
        preview,
        codec=codec,
        student_id=student_id,
        source_revision_id=revision_id,
        now=now,
    )


# ==================================================
# Configuration tests
# ==================================================

def test_missing_configuration_disables_issuance(monkeypatch):
    monkeypatch.delenv(
        RECOVERY_SIGNING_KEY_ENV,
        raising=False,
    )

    assert load_recovery_token_codec() is None


def test_valid_environment_key_loads_codec(monkeypatch):
    monkeypatch.setenv(
        RECOVERY_SIGNING_KEY_ENV,
        KEY_HEX,
    )

    codec = load_recovery_token_codec()

    assert isinstance(codec, RecoveryProposalTokenCodec)
    assert KEY_HEX not in repr(codec)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "a" * 63,
        "a" * 65,
        "g" * 64,
        "A" * 64,
        " " + "a" * 64,
    ],
)
def test_malformed_configuration_fails_closed(value):
    with pytest.raises(
        RecoveryTokenConfigurationError,
        match="Recovery signing key configuration is invalid",
    ) as error:
        load_recovery_token_codec(
            {RECOVERY_SIGNING_KEY_ENV: value}
        )

    if value:
        assert value not in str(error.value)


def test_explicit_configuration_does_not_fall_back_to_environment(
    monkeypatch,
):
    monkeypatch.setenv(
        RECOVERY_SIGNING_KEY_ENV,
        KEY_HEX,
    )

    assert load_recovery_token_codec({}) is None


# ==================================================
# Real proposal issuance tests
# ==================================================

@pytest.mark.parametrize("outcome", ["ready", "partial"])
def test_real_proposal_is_signed_with_exact_fingerprints(outcome):
    preview = make_preview(outcome)

    codec = load_recovery_token_codec(
        {RECOVERY_SIGNING_KEY_ENV: KEY_HEX}
    )

    token = issue(preview, codec=codec)

    assert isinstance(token, str)

    # Authenticate independently with the known fixture key.
    verifier = RecoveryProposalTokenCodec(KEY)

    claims = verifier.verify(
        token,
        student_id=STUDENT,
        source_revision_id=REVISION,
        now=NOW,
    )

    binding = claims.binding

    assert binding.student_id == STUDENT
    assert binding.plan_id == PLAN
    assert binding.source_revision_id == REVISION
    assert binding.source_revision_number == 2
    assert binding.proposal_id == PROPOSAL
    assert binding.status == outcome
    assert binding.evaluated_at == at(12)
    assert binding.max_block_minutes == 60

    assert binding.evidence_fingerprint == (
        fingerprint_recovery_evidence(preview.evidence)
    )

    assert binding.proposal_fingerprint == (
        fingerprint_recovery_proposal(preview.proposal)
    )

    assert claims.issued_at == NOW

    assert claims.expires_at == (
        NOW + timedelta(seconds=TOKEN_LIFETIME_SECONDS)
    )


@pytest.mark.parametrize("early_review", [True, False])
def test_review_required_preview_is_never_signed(early_review):
    preview = make_preview("needs_review")

    if early_review:
        preview = replace(
            preview,
            proposal=None,
            evidence=None,
        )

    assert issue(
        preview,
        codec=RecoveryProposalTokenCodec(KEY),
    ) is None


def test_disabled_codec_does_not_issue_token():
    assert issue(
        make_preview(),
        codec=None,
    ) is None


def test_future_evaluation_does_not_issue_token():
    assert issue(
        make_preview(),
        codec=RecoveryProposalTokenCodec(KEY),
        now=at(11),
    ) is None


def test_elapsed_proposed_block_does_not_issue_token():
    preview = make_preview()

    assert preview.proposal.proposed_blocks

    first_start = min(
        block.interval.start_at
        for block in preview.proposal.proposed_blocks
    )

    assert issue(
        preview,
        codec=RecoveryProposalTokenCodec(KEY),
        now=first_start,
    ) is None


def test_actionable_preview_requires_complete_evidence():
    preview = replace(
        make_preview(),
        evidence=None,
    )

    with pytest.raises(
        RecoveryTokenIssuanceError,
        match="Complete recovery evidence",
    ):
        issue(
            preview,
            codec=RecoveryProposalTokenCodec(KEY),
        )


def test_naive_server_time_is_rejected():
    with pytest.raises(
        RecoveryTokenIssuanceError,
        match="Timezone-aware server time",
    ):
        issue(
            make_preview(),
            codec=RecoveryProposalTokenCodec(KEY),
            now=NOW.replace(tzinfo=None),
        )


@pytest.mark.parametrize(
    "mismatch",
    [
        "authenticated_student",
        "requested_revision",
        "revision_number",
        "preview_plan",
        "current_plan",
        "proposal_source_plan",
        "proposal_evaluation",
        "proposal_status",
    ],
)
def test_inconsistent_binding_is_not_signed(mismatch):
    preview = make_preview()
    student = STUDENT
    revision = REVISION

    if mismatch == "authenticated_student":
        student = uid(99)

    elif mismatch == "requested_revision":
        revision = uid(99)

    elif mismatch == "revision_number":
        preview = replace(
            preview,
            source_revision_number=3,
        )

    elif mismatch == "preview_plan":
        preview = replace(
            preview,
            source_plan_id=uid(99),
        )

    elif mismatch == "current_plan":
        preview = replace(
            preview,
            evidence=replace(
                preview.evidence,
                current_plan_id=uid(99),
            ),
        )

    elif mismatch == "proposal_source_plan":
        preview = replace(
            preview,
            proposal=replace(
                preview.proposal,
                source_plan_id=uid(99),
            ),
        )

    elif mismatch == "proposal_evaluation":
        preview = replace(
            preview,
            proposal=replace(
                preview.proposal,
                evaluated_at=at(11),
            ),
        )

    elif mismatch == "proposal_status":
        preview = replace(
            preview,
            status=RecoveryProposalStatus.PARTIAL,
        )

    with pytest.raises(
        RecoveryTokenIssuanceError,
        match="Recovery preview binding is inconsistent",
    ):
        issue(
            preview,
            codec=RecoveryProposalTokenCodec(KEY),
            student_id=student,
            revision_id=revision,
        )


# ==================================================
# HTTP integration through the registered application
# ==================================================

@pytest.fixture
def token_http_api(monkeypatch):
    """Real routing and authentication; isolated database collaborators."""

    from types import SimpleNamespace
    from unittest.mock import MagicMock

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import SessionTransactionOrigin

    from app.api.v1 import recovery_preview
    from app.main import create_app

    auth_token = "test-only-recovery-http-" + ("A" * 40)

    monkeypatch.setenv("TIMEWISE_ENVIRONMENT", "development")
    monkeypatch.setenv("TIMEWISE_AUTH_MODE", "local-demo")
    monkeypatch.setenv("TIMEWISE_DEMO_STUDENT_ID", str(STUDENT))
    monkeypatch.setenv("TIMEWISE_DEMO_TOKEN", auth_token)

    monkeypatch.setenv(
        RECOVERY_SIGNING_KEY_ENV,
        KEY_HEX,
    )

    session = MagicMock()

    session.get_transaction.return_value = SimpleNamespace(
        is_active=True,
        origin=SessionTransactionOrigin.BEGIN,
    )

    session.is_active = True
    session.in_nested_transaction.return_value = False
    session.scalar.return_value = STUDENT

    state = {
        "preview": make_preview(),
        "now": NOW,
        "service_calls": [],
        "clock_calls": 0,
        "issuer_calls": 0,
    }

    class IsolatedRecoveryService:
        def __init__(self, *repositories):
            assert len(repositories) == 3

            session.scalar.assert_called_once()

            session.begin.return_value.__enter__.assert_called_once_with()

        def preview_for_student(self, **kwargs):
            session.scalar.assert_called_once()

            session.begin.return_value.__exit__.assert_not_called()

            state["service_calls"].append(kwargs)

            return state["preview"]

    def trusted_clock():
        session.begin.return_value.__enter__.assert_called_once_with()
        session.begin.return_value.__exit__.assert_not_called()

        assert len(state["service_calls"]) == 1

        state["clock_calls"] += 1

        return state["now"]

    original_issuer = recovery_preview.issue_recovery_preview_token

    def capture_issuer(preview, **kwargs):
        session.begin.return_value.__exit__.assert_not_called()

        assert state["clock_calls"] == 1
        assert preview is state["preview"]

        state["issuer_calls"] += 1

        return original_issuer(preview, **kwargs)

    monkeypatch.setattr(
        recovery_preview,
        "ReadOnlyRecoveryOrchestrationService",
        IsolatedRecoveryService,
    )

    monkeypatch.setattr(
        recovery_preview,
        "recovery_server_now",
        trusted_clock,
    )

    monkeypatch.setattr(
        recovery_preview,
        "issue_recovery_preview_token",
        capture_issuer,
    )

    monkeypatch.setattr(
        recovery_preview,
        "uuid4",
        lambda: PROPOSAL,
    )

    application = create_app()

    def isolated_session():
        yield session

    application.dependency_overrides[
        recovery_preview.get_db_session
    ] = isolated_session

    endpoint = (
        f"/api/v1/planning/revisions/{REVISION}"
        "/recovery/preview"
    )

    headers = {
        "Authorization": f"Bearer {auth_token}"
    }

    body = {
        "evaluated_at": at(12).isoformat(),
        "max_block_minutes": 60,
    }

    try:
        with TestClient(application) as client:
            yield (
                client,
                state,
                session,
                endpoint,
                headers,
                body,
            )
    finally:
        application.dependency_overrides.clear()


def assert_preview_did_not_persist(session):
    session.add.assert_not_called()
    session.add_all.assert_not_called()
    session.flush.assert_not_called()
    session.delete.assert_not_called()
    session.execute.assert_not_called()
    session.commit.assert_not_called()


@pytest.mark.parametrize("outcome", ["ready", "partial"])
def test_http_issues_authenticated_proposal_reference(
    token_http_api, outcome
):
    client, state, session, endpoint, headers, body = token_http_api

    preview = make_preview(outcome)
    state["preview"] = preview

    response = client.post(
        endpoint,
        headers=headers,
        json=body,
    )

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"

    payload = response.json()

    assert payload["status"] == outcome
    assert payload["can_propose_blocks"] is True
    assert payload["proposal_id"] == str(PROPOSAL)

    token = payload["proposal_token"]

    assert isinstance(token, str)

    verifier = RecoveryProposalTokenCodec(KEY)

    claims = verifier.verify(
        token,
        student_id=STUDENT,
        source_revision_id=REVISION,
        now=NOW,
    )

    assert claims.issued_at == NOW
    assert claims.binding.evaluated_at == at(12)
    assert claims.binding.plan_id == PLAN
    assert claims.binding.proposal_id == PROPOSAL
    assert claims.binding.status == outcome
    assert claims.binding.max_block_minutes == 60

    assert claims.binding.evidence_fingerprint == (
        fingerprint_recovery_evidence(preview.evidence)
    )

    assert claims.binding.proposal_fingerprint == (
        fingerprint_recovery_proposal(preview.proposal)
    )

    assert state["clock_calls"] == 1
    assert state["issuer_calls"] == 1

    assert state["service_calls"] == [
        {
            "student_id": STUDENT,
            "revision_id": REVISION,
            "proposal_id": PROPOSAL,
            "evaluated_at": at(12),
            "max_block_minutes": 60,
        }
    ]

    assert "student_id" not in payload
    assert "evidence" not in payload
    assert KEY_HEX not in response.text

    session.begin.assert_called_once_with()
    session.scalar.assert_called_once()

    session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )

    assert_preview_did_not_persist(session)


@pytest.mark.parametrize(
    "mode",
    [
        "disabled",
        "review",
        "future_evaluation",
        "elapsed_block",
    ],
)
def test_http_preserves_preview_when_token_is_withheld(
    token_http_api, monkeypatch, mode
):
    client, state, session, endpoint, headers, body = token_http_api

    if mode == "disabled":
        monkeypatch.delenv(
            RECOVERY_SIGNING_KEY_ENV,
            raising=False,
        )

    elif mode == "review":
        state["preview"] = make_preview("needs_review")

    elif mode == "future_evaluation":
        state["now"] = at(11)

    elif mode == "elapsed_block":
        state["now"] = min(
            block.interval.start_at
            for block in state["preview"].proposal.proposed_blocks
        )

    response = client.post(
        endpoint,
        headers=headers,
        json=body,
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["proposal_token"] is None
    assert response.headers["Cache-Control"] == "no-store"

    if mode == "review":
        assert payload["status"] == "needs_review"
        assert payload["can_propose_blocks"] is False
        assert payload["proposal_id"] is None
        assert payload["proposed_blocks"] == []
    else:
        assert payload["status"] == "ready"
        assert payload["can_propose_blocks"] is True
        assert payload["proposal_id"] == str(PROPOSAL)
        assert payload["proposed_blocks"]

    expected_calls = 0 if mode == "disabled" else 1

    assert state["clock_calls"] == expected_calls
    assert state["issuer_calls"] == expected_calls

    session.begin.return_value.__exit__.assert_called_once_with(
        None, None, None
    )

    assert_preview_did_not_persist(session)


def test_http_invalid_signing_configuration_fails_closed(
    token_http_api, monkeypatch
):
    client, state, session, endpoint, headers, body = token_http_api

    invalid_secret = "synthetic-invalid-signing-configuration"

    monkeypatch.setenv(
        RECOVERY_SIGNING_KEY_ENV,
        invalid_secret,
    )

    response = client.post(
        endpoint,
        headers=headers,
        json=body,
    )

    assert response.status_code == 503

    assert response.json() == {
        "detail": "Recovery token signing is unavailable."
    }

    assert invalid_secret not in response.text
    assert state["clock_calls"] == 0
    assert state["issuer_calls"] == 0

    session.begin.return_value.__exit__.assert_called_once()

    assert_preview_did_not_persist(session)


def test_http_unauthenticated_request_never_reaches_issuance(
    token_http_api, monkeypatch
):
    client, state, session, endpoint, headers, body = token_http_api

    monkeypatch.setenv(
        RECOVERY_SIGNING_KEY_ENV,
        "synthetic-invalid-key",
    )

    response = client.post(
        endpoint,
        json=body,
    )

    assert response.status_code == 401
    assert state["service_calls"] == []
    assert state["issuer_calls"] == 0
    assert state["clock_calls"] == 0

    session.begin.assert_not_called()
    session.scalar.assert_not_called()


def test_http_client_cannot_supply_proposal_token(token_http_api):
    client, state, session, endpoint, headers, body = token_http_api

    response = client.post(
        endpoint,
        headers=headers,
        json={
            **body,
            "proposal_token": "client-supplied-reference",
        },
    )

    assert response.status_code == 422
    assert state["service_calls"] == []
    assert state["issuer_calls"] == 0

    session.begin.assert_not_called()
    session.scalar.assert_not_called()


def test_http_missing_revision_never_reaches_issuance(
    token_http_api, monkeypatch
):
    client, state, session, endpoint, headers, body = token_http_api

    state["preview"] = None

    monkeypatch.setenv(
        RECOVERY_SIGNING_KEY_ENV,
        "synthetic-invalid-key",
    )

    response = client.post(
        endpoint,
        headers=headers,
        json=body,
    )

    assert response.status_code == 404

    assert response.json() == {
        "detail": "Study plan revision not found."
    }

    assert state["issuer_calls"] == 0
    assert state["clock_calls"] == 0

    assert_preview_did_not_persist(session)


def test_response_schema_rejects_token_on_review_preview():
    from pydantic import ValidationError

    from app.api.v1.recovery_preview import _preview_response
    from app.api.v1.recovery_preview_schemas import (
        RecoveryPreviewResponse,
    )

    preview = make_preview("needs_review")

    response = _preview_response(
        preview,
        evaluated_at=at(12),
    )

    with pytest.raises(
        ValidationError,
        match="Review-required previews cannot contain a token",
    ):
        RecoveryPreviewResponse.model_validate(
            {
                **response.model_dump(),
                "proposal_token": "synthetic-token",
            }
        )


@pytest.mark.parametrize("invalid_token", ["", "x" * 4097])
def test_response_schema_rejects_invalid_token_length(
    invalid_token,
):
    from pydantic import ValidationError

    from app.api.v1.recovery_preview import _preview_response
    from app.api.v1.recovery_preview_schemas import (
        RecoveryPreviewResponse,
    )

    response = _preview_response(
        make_preview(),
        evaluated_at=at(12),
    )

    with pytest.raises(ValidationError):
        RecoveryPreviewResponse.model_validate(
            {
                **response.model_dump(),
                "proposal_token": invalid_token,
            }
        )


def test_http_inconsistent_evidence_binding_fails_closed(
    token_http_api,
):
    client, state, session, endpoint, headers, body = token_http_api

    original = state["preview"]

    state["preview"] = replace(
        original,
        evidence=replace(
            original.evidence,
            source_revision_number=99,
        ),
    )

    response = client.post(
        endpoint,
        headers=headers,
        json=body,
    )

    assert response.status_code == 500

    assert response.json() == {
        "detail": "Recovery proposal binding is inconsistent."
    }

    assert state["issuer_calls"] == 1

    assert_preview_did_not_persist(session)


def test_http_request_settings_must_match_signed_evidence(
    token_http_api,
):
    client, state, session, endpoint, headers, body = token_http_api

    response = client.post(
        endpoint,
        headers=headers,
        json={
            **body,
            "max_block_minutes": 30,
        },
    )

    assert response.status_code == 500

    assert response.json() == {
        "detail": "Recovery proposal binding is inconsistent."
    }

    assert state["issuer_calls"] == 0
    assert state["clock_calls"] == 0

    assert_preview_did_not_persist(session)


# ==================================================
# Authenticated reconstruction and freshness validation
# ==================================================

from app.application.planning.recovery_proposal_freshness import (
    RecoveryProposalFreshnessError,
    VerifiedRecoveryProposal,
    reconstruct_verified_recovery_proposal,
)
from app.application.planning.recovery_proposal_token import (
    RecoveryProposalTokenError,
)


def make_freshness_case(outcome="ready", *, issued_at=NOW):
    """Real recovery orchestration with isolated reader collaborators."""

    from types import SimpleNamespace
    from unittest.mock import Mock

    from app.application.planning.recovery_orchestration import (
        ReadOnlyRecoveryOrchestrationService,
    )

    original = make_preview(outcome)
    evidence = original.evidence

    historical = SimpleNamespace(
        revision_id=REVISION,
        revision_number=original.source_revision_number,
        plan=evidence.source_plan,
        result_snapshot={
            "schema_version": 1,
            "evaluated_at": (
                evidence.generation.evaluated_at.isoformat()
            ),
            "allocations": [
                {
                    "task_id": str(item.task_id),
                    "allocated_minutes": item.allocated_minutes,
                    "unallocated_minutes": item.unallocated_minutes,
                }
                for item in evidence.generation.allocations
            ],
        },
    )

    revisions = Mock(
        spec=[
            "get_for_student",
            "get_latest_for_plan",
            "get_current_plan_id_for_student",
        ]
    )

    revisions.get_for_student.return_value = historical
    revisions.get_latest_for_plan.return_value = historical
    revisions.get_current_plan_id_for_student.return_value = PLAN

    reports = Mock(spec=["list_for_revision"])
    reports.list_for_revision.return_value = evidence.reports

    inputs = Mock(spec=["load_for_student"])
    inputs.load_for_student.return_value = evidence.current_inputs

    orchestration = ReadOnlyRecoveryOrchestrationService(
        revisions,
        reports,
        inputs,
    )

    codec = RecoveryProposalTokenCodec(KEY)

    token = issue(
        original,
        codec=codec,
        now=issued_at,
    )

    assert isinstance(token, str)

    return SimpleNamespace(
        original=original,
        historical=historical,
        revisions=revisions,
        reports=reports,
        inputs=inputs,
        orchestration=orchestration,
        codec=codec,
        token=token,
        issued_at=issued_at,
    )


def verify_freshness(case, *, now=None, clock=None,
                     student_id=STUDENT, revision_id=REVISION):
    if clock is None:
        instant = case.issued_at if now is None else now
        clock = lambda: instant

    return reconstruct_verified_recovery_proposal(
        case.token,
        codec=case.codec,
        service=case.orchestration,
        student_id=student_id,
        source_revision_id=revision_id,
        clock=clock,
    )


@pytest.mark.parametrize("outcome", ["ready", "partial"])
def test_freshness_reconstructs_actual_orchestration(outcome):
    case = make_freshness_case(outcome)

    result = verify_freshness(case)

    assert isinstance(result, VerifiedRecoveryProposal)

    assert result.proposal.proposal_id == PROPOSAL
    assert result.proposal.status.value == outcome
    assert result.verified_at == NOW

    assert result.claims.binding.evaluated_at == at(12)
    assert result.claims.binding.max_block_minutes == 60

    assert fingerprint_recovery_evidence(
        result.evidence
    ) == fingerprint_recovery_evidence(
        case.original.evidence
    )

    assert fingerprint_recovery_proposal(
        result.proposal
    ) == fingerprint_recovery_proposal(
        case.original.proposal
    )

    case.revisions.get_for_student.assert_called_once_with(
        STUDENT, REVISION
    )

    case.revisions.get_latest_for_plan.assert_called_once_with(
        STUDENT, PLAN
    )

    case.revisions.get_current_plan_id_for_student.assert_called_once_with(
        STUDENT
    )

    case.reports.list_for_revision.assert_called_once_with(
        STUDENT, REVISION
    )

    case.inputs.load_for_student.assert_called_once_with(
        STUDENT
    )


@pytest.mark.parametrize(
    "failure",
    ["foreign_student", "foreign_revision", "expired", "tampered"],
)
def test_freshness_authenticates_before_repository_reads(failure):
    case = make_freshness_case()

    kwargs = {}

    if failure == "foreign_student":
        kwargs["student_id"] = uid(99)

    elif failure == "foreign_revision":
        kwargs["revision_id"] = uid(99)

    elif failure == "expired":
        kwargs["now"] = NOW + timedelta(
            seconds=TOKEN_LIFETIME_SECONDS
        )

    elif failure == "tampered":
        case.token += "="

    with pytest.raises(RecoveryProposalTokenError):
        verify_freshness(case, **kwargs)

    assert case.revisions.mock_calls == []
    assert case.reports.mock_calls == []
    assert case.inputs.mock_calls == []


@pytest.mark.parametrize(
    "change",
    [
        "task_title",
        "task_effort",
        "availability",
        "commitment",
        "session_report",
        "historical_generation_time",
    ],
)
def test_freshness_rejects_changed_authoritative_evidence(change):
    from app.domain.planning.commitment import Commitment

    case = make_freshness_case()

    current = case.inputs.load_for_student.return_value

    if change == "task_title":
        case.inputs.load_for_student.return_value = replace(
            current,
            tasks=(
                replace(
                    current.tasks[0],
                    title="Updated academic task",
                ),
                *current.tasks[1:],
            ),
        )

    elif change == "task_effort":
        case.inputs.load_for_student.return_value = replace(
            current,
            tasks=(
                replace(
                    current.tasks[0],
                    remaining_effort_minutes=90,
                ),
                *current.tasks[1:],
            ),
        )

    elif change == "availability":
        case.inputs.load_for_student.return_value = replace(
            current,
            availability=(
                replace(
                    current.availability[0],
                    id=uid(99),
                ),
            ),
        )

    elif change == "commitment":
        case.inputs.load_for_student.return_value = replace(
            current,
            commitments=(
                Commitment(
                    id=uid(99),
                    student_id=STUDENT,
                    title="Additional commitment",
                    interval=TimeInterval(at(19), at(20)),
                    confirmed=True,
                ),
            ),
        )

    elif change == "session_report":
        original_report = case.reports.list_for_revision.return_value[0]

        case.reports.list_for_revision.return_value = (
            replace(
                original_report,
                completed_minutes=31,
            ),
        )

    elif change == "historical_generation_time":
        case.historical.result_snapshot["evaluated_at"] = (
            at(6).isoformat()
        )

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        verify_freshness(case)

    assert error.value.reason == "evidence_fingerprint_changed"


@pytest.mark.parametrize(
    "change,reason",
    [
        (
            "missing_revision",
            "source_revision_unavailable",
        ),
        (
            "newer_revision",
            "source_revision_no_longer_eligible",
        ),
        (
            "different_current_plan",
            "source_revision_no_longer_eligible",
        ),
        (
            "no_current_plan",
            "source_revision_no_longer_eligible",
        ),
        (
            "unreported_past_session",
            "source_revision_no_longer_eligible",
        ),
    ],
)
def test_freshness_rejects_ineligible_recovery_source(change, reason):
    from types import SimpleNamespace

    case = make_freshness_case()

    if change == "missing_revision":
        case.revisions.get_for_student.return_value = None

    elif change == "newer_revision":
        case.revisions.get_latest_for_plan.return_value = (
            SimpleNamespace(
                revision_id=uid(99),
                revision_number=3,
                plan=case.historical.plan,
                result_snapshot=case.historical.result_snapshot,
            )
        )

    elif change == "different_current_plan":
        case.revisions.get_current_plan_id_for_student.return_value = uid(99)

    elif change == "no_current_plan":
        case.revisions.get_current_plan_id_for_student.return_value = None

    elif change == "unreported_past_session":
        case.reports.list_for_revision.return_value = ()

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        verify_freshness(case)

    assert error.value.reason == reason


def test_freshness_rejects_changed_proposal_with_identical_evidence(
    monkeypatch,
):
    from app.application.planning import recovery_orchestration

    case = make_freshness_case()

    original_generate = (
        recovery_orchestration.generate_recovery_proposal
    )

    def changed_generate(**kwargs):
        proposal = original_generate(**kwargs)

        first = proposal.ranked_tasks[0]

        explanation = replace(
            first.explanation,
            contributions=(
                replace(
                    first.explanation.contributions[0],
                    reason="Changed priority explanation",
                ),
                *first.explanation.contributions[1:],
            ),
        )

        return replace(
            proposal,
            ranked_tasks=(
                replace(first, explanation=explanation),
                *proposal.ranked_tasks[1:],
            ),
        )

    monkeypatch.setattr(
        recovery_orchestration,
        "generate_recovery_proposal",
        changed_generate,
    )

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        verify_freshness(case)

    assert error.value.reason == "proposal_fingerprint_changed"


def test_freshness_rejects_proposed_session_at_start_boundary():
    original = make_preview()

    first_start = min(
        block.interval.start_at
        for block in original.proposal.proposed_blocks
    )

    case = make_freshness_case(
        issued_at=first_start - timedelta(seconds=30),
    )

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        verify_freshness(case, now=first_start)

    assert error.value.reason == "proposed_session_has_started"


def test_freshness_rejects_protected_session_classification_change():
    # In the partial scenario, the protected session starts at
    # 15:00 and the available new capacity starts at 16:00.
    case = make_freshness_case(
        "partial",
        issued_at=at(15) - timedelta(seconds=30),
    )

    assert case.original.proposal.protected_blocks

    assert min(
        block.interval.start_at
        for block in case.original.proposal.proposed_blocks
    ) > at(15)

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        verify_freshness(case, now=at(15))

    assert error.value.reason == "session_classification_changed"


def test_freshness_rejects_token_expiring_during_reconstruction():
    case = make_freshness_case()

    observations = iter(
        [
            NOW,
            NOW + timedelta(seconds=TOKEN_LIFETIME_SECONDS),
        ]
    )

    with pytest.raises(RecoveryProposalTokenError):
        verify_freshness(
            case,
            clock=lambda: next(observations),
        )

    case.revisions.get_for_student.assert_called_once()
    case.inputs.load_for_student.assert_called_once()


def test_freshness_rejects_backwards_server_clock():
    case = make_freshness_case()

    observations = iter(
        [
            NOW + timedelta(seconds=10),
            NOW + timedelta(seconds=5),
        ]
    )

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        verify_freshness(
            case,
            clock=lambda: next(observations),
        )

    assert error.value.reason == "server_clock_moved_backwards"


def test_freshness_rejects_naive_server_clock():
    case = make_freshness_case()

    with pytest.raises(
        ValueError,
        match="Timezone-aware trusted server time",
    ):
        verify_freshness(
            case,
            now=NOW.replace(tzinfo=None),
        )

    assert case.revisions.mock_calls == []


def test_freshness_temporal_policy_rejects_crossed_deadline():
    from app.application.planning.recovery_proposal_freshness import (
        _validate_temporal_freshness,
    )

    # Isolate the deadline predicate with a task whose deadline
    # crosses before the first proposed or protected session.
    preview = make_preview()

    evidence = preview.evidence
    current = evidence.current_inputs

    changed = replace(
        evidence,
        current_inputs=replace(
            current,
            tasks=(
                replace(
                    current.tasks[0],
                    due_at=at(12) + timedelta(minutes=2),
                ),
                *current.tasks[1:],
            ),
        ),
    )

    with pytest.raises(
        RecoveryProposalFreshnessError
    ) as error:
        _validate_temporal_freshness(
            evidence=changed,
            proposal=preview.proposal,
            now=at(12) + timedelta(minutes=2),
        )

    assert error.value.reason == "academic_deadline_crossed"


# M9.6.3B.2 - Trusted confirmation timing.


@pytest.mark.parametrize(
    "elapsed_seconds",
    [2, TOKEN_LIFETIME_SECONDS, -1],
)
def test_live_confirmation_preview_uses_server_time(
    token_http_api, monkeypatch, elapsed_seconds
):
    from app.api.v1 import recovery_preview
    from app.application.planning.recovery_proposal_token import (
        confirmation_scheduling_floor,
    )

    client, state, session, endpoint, headers, body = token_http_api

    case = make_freshness_case()

    # Make capacity available immediately so the scheduling
    # floor materially changes the computed proposal.
    inputs = case.original.evidence.current_inputs

    availability = replace(
        inputs.availability[0],
        interval=TimeInterval(at(12), at(20)),
    )

    case.inputs.load_for_student.return_value = replace(
        inputs,
        availability=(availability,),
    )

    monkeypatch.setattr(
        recovery_preview,
        "ReadOnlyRecoveryOrchestrationService",
        lambda *args: case.orchestration,
    )

    instants = iter((
        NOW,
        NOW + timedelta(seconds=elapsed_seconds),
    ))

    monkeypatch.setattr(
        recovery_preview,
        "recovery_server_now",
        lambda: next(instants),
    )

    monkeypatch.setattr(
        recovery_preview,
        "issue_recovery_preview_token",
        issue_recovery_preview_token,
    )

    response = client.post(
        endpoint,
        headers=headers,
        json={
            **body,
            "evaluated_at": at(11).isoformat(),
            "for_acceptance": True,
        },
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["status"] == "ready"
    assert response.headers["Cache-Control"] == "no-store"
    assert datetime.fromisoformat(payload["evaluated_at"]) == NOW

    floor = confirmation_scheduling_floor(NOW)

    assert payload["proposed_blocks"]

    assert min(
        datetime.fromisoformat(block["interval"]["start_at"])
        for block in payload["proposed_blocks"]
    ) == floor

    if elapsed_seconds != 2:
        assert payload["proposal_token"] is None
        return

    case.token = payload["proposal_token"]
    assert isinstance(case.token, str)

    checked_at = NOW + timedelta(seconds=2)

    verified = reconstruct_verified_recovery_proposal(
        case.token,
        codec=case.codec,
        service=case.orchestration,
        student_id=STUDENT,
        source_revision_id=REVISION,
        clock=lambda: checked_at,
        require_confirmation_window=True,
    )

    assert verified.claims.binding.evaluated_at == NOW
    assert verified.claims.binding.scheduling_not_before == floor
    assert verified.evidence.scheduling_not_before == floor
    assert verified.claims.issued_at == NOW

    assert verified.claims.expires_at == (
        NOW + timedelta(seconds=TOKEN_LIFETIME_SECONDS)
    )

    assert verified.proposal.protected_blocks == (
        case.original.proposal.protected_blocks
    )

    assert [
        str(block.id)
        for block in verified.proposal.proposed_blocks
    ] == [
        block["id"] for block in payload["proposed_blocks"]
    ]

    assert_preview_did_not_persist(session)


def test_acceptance_verification_rejects_legacy_preview_token():
    case = make_freshness_case()

    with pytest.raises(RecoveryProposalFreshnessError) as error:
        reconstruct_verified_recovery_proposal(
            case.token,
            codec=case.codec,
            service=case.orchestration,
            student_id=STUDENT,
            source_revision_id=REVISION,
            clock=lambda: NOW,
            require_confirmation_window=True,
        )

    assert error.value.reason == "confirmation_window_required"
    assert case.revisions.mock_calls == []
    assert case.reports.mock_calls == []
    assert case.inputs.mock_calls == []


def test_client_cannot_supply_confirmation_floor(token_http_api):
    client, state, session, endpoint, headers, body = token_http_api

    response = client.post(
        endpoint,
        headers=headers,
        json={
            **body,
            "for_acceptance": True,
            "scheduling_not_before": at(12).isoformat(),
        },
    )

    assert response.status_code == 422
    session.begin.assert_not_called()
