# TimeWise - FA2 Recovery Acceptance Design

**Functional area:** FA2 - Scheduling and Adaptive Recovery

**Checkpoint:** M9.6.1B

**Status:** Historical M9.6.1B design contract. Core implementation and technical validation subsequently completed through M9.6.8; see Section 11. Formal acceptance remains pending.

**Implementation baseline:** `3f535d1a5af7e8cdb416e73788cb869f60494024`

**Branch:** `feature/m9-fa2-adaptive-recovery`

**Related documents:**

- [API Contract Matrix](API_CONTRACT_MATRIX.md)
- [Model Traceability](model-traceability.md)
- [ADR-001: Layered Modular Monolith](ADR-001-layered-modular-monolith.md)
- [Architectural Release Test Plan](../testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md)

## 1. Purpose

Extend the implemented read-only adaptive recovery workflow with an
explicit, student-controlled acceptance operation.

Acceptance must safely persist a reviewed recovery schedule while
preserving historical evidence, confirmed progress, student ownership,
protected sessions and transactional consistency.

This design does not authorize autonomous plan replacement.

## 2. Existing implementation baseline

The M9.5.5 checkpoint provides:

- Immutable study-plan revisions.
- Confirmed historical study-session reporting.
- Remaining-effort reconciliation.
- Protected active and future study blocks.
- Explainable ready, partial and needs-review recovery results.
- Authenticated read-only recovery-preview API.
- React recovery-preview presentation and invalidation.
- Dedicated real PostgreSQL recovery integration coverage.

The validated baseline recorded 753 standard backend passes,
one dedicated PostgreSQL integration pass, 22 frontend API-client
passes, 71 non-live browser passes and a successful production build.

These results do not establish recovery acceptance, production
readiness or independent-user acceptance.

## 3. Source-backed architectural findings

The existing persistent-planning endpoint acquires a student-row lock
before reading scheduling inputs and saving a plan.

The existing plan repository replaces current blocks and appends a new
historical revision inside a caller-managed transaction.

Other scheduling-relevant mutation endpoints open transactions but do
not all visibly participate in the same student-row locking protocol.

Historical session reporting additionally locks the particular
historical block being reported.

The recovery-preview endpoint generates an ephemeral proposal UUID.
It does not persist that proposal or create an acceptance receipt.

The recovery allocation contains newly proposed blocks only.
Protected blocks remain separate.

The historical evidence parser checks whether allocated minutes match
actual archived block durations.

Consequently, acceptance cannot safely persist the raw recovery
allocation as a complete replacement plan.

## 4. Acceptance invariants

### A01 - Explicit student decision

The student must review and explicitly confirm an actionable proposal.

Requesting a preview must not accept it.

No background action may silently replace a saved plan.

### A02 - Authenticated ownership

Student identity must be derived from the existing authentication
dependency, never from a client-controlled body field.

All source plans, revisions, tasks, reports and acceptance receipts
must belong to that authenticated student.

Foreign or inaccessible identifiers must not disclose another
student's academic information.

### A03 - Authoritative proposal identity

An ephemeral proposal UUID alone is insufficient authorization.

The proposed design uses a server-authenticated, expiring acceptance
token that binds:

- Token schema and purpose.
- Authenticated student identity.
- Source plan and revision identities.
- Proposal identity.
- Evaluation and scheduling settings.
- Canonical evidence fingerprint.
- Canonical proposal fingerprint.
- Server-issued creation and expiration timestamps.

Use a maintained cryptographic implementation and a securely
configured server-side signing key.

Do not hard-code secrets or expose signing material in React, logs,
fixtures or committed configuration.

Token verification does not replace database ownership validation
or transaction-safe freshness checks.

### A04 - Coherent evidence

Acceptance must re-read and validate relevant evidence, including:

- Source revision and its immutable generation snapshot.
- Current saved plan and latest applicable revision.
- Current academic tasks and remaining effort.
- Current availability and commitments.
- Applicable confirmed session reports.
- Recovery lineage and already-applied progress.
- Evaluation settings and recovery policy version.

Fingerprinting must use deterministic ordering and canonical
representation of UUIDs, timestamps, decimal values and collections.

Equivalent evidence must produce equivalent fingerprints.
Materially changed evidence must invalidate the proposal.

The server must reproduce and verify the proposal rather than trust
client-supplied replacement blocks, effort totals or explanations.

### A05 - Current-plan eligibility

For the initial acceptance implementation, restrict acceptance to
the student's current applicable plan and its latest revision.

The current persistent API can represent multiple plan identities.
Checking only the latest revision within one older plan is therefore
not necessarily sufficient to establish current-plan eligibility.

Superseded source plans or revisions must not be silently revived.

### A06 - Time safety

Use trusted server time for acceptance eligibility.

Preview evaluation and proposed scheduling start are distinct concepts.

Do not classify sessions as elapsed merely because a scheduling
lead-time boundary occurs in the future.

New blocks must not begin before the actual acceptance time.

If time has changed the validity of the reviewed proposal, reject it
and request a fresh preview rather than silently moving blocks.

The precise lead-time and token-expiration settings remain subject
to implementation review and deterministic clock-based testing.

### A07 - Recovery result eligibility

A ready proposal may be accepted after all checks pass.

A partial proposal may be accepted only after explicitly disclosing
remaining unallocated work to the student.

A needs-review result cannot be accepted.

No-op acceptance should not create a redundant revision unless
there is a meaningful progress or planning-state change.

### A08 - Protected study sessions

Preserve protected block identity, task identity, student ownership
and exact time interval.

New blocks must not overlap protected blocks or other accepted blocks.

All accepted blocks must satisfy the applicable capacity and
deadline rules.

### A09 - Complete accepted-plan composition

The accepted plan consists of protected blocks plus validated new
recovery blocks.

Retain the existing source plan identity.

Do not use the recovery proposal UUID as a replacement saved-plan ID.

Historical completed, partial and missed sessions remain available
through their original revisions and reports.

### A10 - Remaining effort and progress lineage

Use confirmed progress and the reconciliation result to determine
the effective remaining effort.

Persist any required remaining-effort update in the same transaction
as accepted-plan persistence.

Do not subtract progress that is already reflected in stored effort.

Record sufficient lineage to identify the original revision and
session evidence consumed by the accepted recovery.

A protected session carried into a new revision must not be counted
twice through reports against different historical aliases.

Do not globally equate every repeated block UUID without validating
lineage: ordinary generation uses deterministic block identities.

Exact retries and late reports against historical aliases require
explicit semantics before acceptance is enabled.

Normal plan regeneration must not silently discard progress lineage
or reapply already-consumed progress.

### A11 - Accepted snapshot consistency

The accepted snapshot must describe the complete saved plan.

For every applicable task:

    effective_remaining_minutes =
        protected_minutes
        + newly_allocated_minutes
        + unallocated_minutes

    accepted_allocated_minutes =
        protected_minutes
        + newly_allocated_minutes

Allocated snapshot minutes must match actual archived block minutes.

Tasks with zero new allocation must not be silently omitted from
the allocation evidence required by subsequent recovery.

Priority explanations for newly scheduled work must retain their
actual evaluation context.

Do not fabricate recalculated priority explanations for protected
sessions.

Any recovery-specific snapshot metadata or schema changes must
remain compatible with saved-plan retrieval, historical evidence
parsing, FA3 consumers and later recovery cycles.

### A12 - Shared transaction protocol

Use the existing student-row locking mechanism as the foundation
for serializing recovery-relevant operations.

Acquire the student lock before reading evidence that will authorize
a write.

The protocol must cover the relevant paths for:

- Ordinary persistent plan generation.
- Academic task creation and updates.
- Availability creation and updates.
- Commitment creation and updates.
- Historical session-report writes.
- FA1 assessment confirmation and its FA2 task handoff.
- Other course/assessment operations if they affect scheduling evidence.
- Future recovery acceptance and related progress writes.

Inspect each affected mutation before modifying it.

Acquire locks in a consistent order, beginning with the student lock,
before narrower report or planning locks.

A preview used to issue an acceptance token must also obtain a coherent
evidence snapshot.

The lock protocol applies across cooperating application transactions.
It does not imply protection against unrestricted external SQL writes.

Do not modify FA4 feedback merely because it uses a transaction.

### A13 - Atomic persistence

The acceptance transaction must encompass:

1. Student-level locking.
2. Ownership and current-plan validation.
3. Idempotency receipt lookup.
4. Proposal authenticity and freshness validation.
5. Server-authoritative proposal reconstruction.
6. Accepted-plan composition and validation.
7. Required remaining-effort updates.
8. Current plan replacement and historical revision creation.
9. Durable recovery acceptance receipt and lineage recording.

A failure must roll back all acceptance writes.

No application repository should independently commit part of the
acceptance operation.

A later scheduling input change may invalidate a previously valid
schedule; transaction safety guarantees consistency at acceptance,
not permanent freshness.

### A14 - Idempotent acceptance

A successful acceptance must produce a durable receipt identifying:

- Student.
- Proposal.
- Source plan and revision.
- Accepted revision.
- Accepted request or proposal fingerprint.
- Acceptance result and timestamp.

Repeated authenticated requests for the same accepted proposal must
return the original acceptance result without adding another revision
or deducting progress again.

A conflicting reuse of proposal identity must be rejected.

Successful retries must remain distinguishable from stale new
acceptance attempts, including retries after token expiry.

Receipt lookup must remain ownership-scoped and must not bypass
request authenticity or conflict checks.

### A15 - Non-destructive failure

Missing evidence, stale proposals, incompatible effort, changed
capacity, invalid tokens and failed persistence must not replace
the existing saved plan.

Review-required and conflict outcomes must provide an understandable
reason and a safe route to requesting a new preview.

## 5. Proposed HTTP boundary

Existing endpoint:

    POST /api/v1/planning/revisions/{revision_id}/recovery/preview

Proposed endpoint:

    POST /api/v1/planning/revisions/{revision_id}/recovery/accept

The acceptance request should contain explicit confirmation and the
server-authenticated proposal reference.

It must not accept authoritative replacement blocks, student identity,
priority scores or remaining-effort values from the client.

Proposed response semantics:

- HTTP 200: accepted result or exact successful retry.
- HTTP 401: missing or invalid authentication.
- HTTP 404: inaccessible source or proposal evidence.
- HTTP 409: stale proposal, conflicting retry or invalid current state.
- HTTP 422: malformed request or invalid confirmation fields.

Precise schemas and error mappings require implementation-level tests.

The response should identify the accepted revision and provide the
saved-plan result or a reliable reference to retrieve that result.

This endpoint is proposed, not registered by this document.

## 6. Illustrative accepted-plan scenario

Original generation:

- Remaining effort: 180 minutes.
- Session A: 60 minutes.
- Session B: 60 minutes.
- Session C: 60 minutes.

Confirmed progress:

- Session A partially completed: 30 minutes.

Recovery:

- Effective remaining effort: 150 minutes.
- Protected sessions B and C: 120 minutes.
- Newly allocated recovery work: 30 minutes.
- Unallocated work: 0 minutes.

Expected acceptance:

- Original plan identity retained.
- Original revision and report preserved.
- Required remaining effort set to 150 minutes exactly once.
- Protected sessions B and C retained with their original identities.
- New recovery block added.
- Accepted snapshot allocated total: 150 minutes.
- Accepted snapshot unallocated total: 0 minutes.
- Exactly one new historical revision and acceptance receipt.

A later recovery must reconcile against the new 150-minute baseline,
without subtracting the original 30 minutes again.

## 7. Required verification

| ID | Scenario | Expected result |
| --- | --- | --- |
| RA-01 | Accept valid ready proposal | One correct new revision |
| RA-02 | Accept valid partial proposal | Unallocated work remains explicit |
| RA-03 | Accept needs-review result | Rejected; no writes |
| RA-04 | Missing explicit confirmation | Rejected; no writes |
| RA-05 | Foreign student proposal | Rejected without information leakage |
| RA-06 | Tampered proposal token | Rejected; no writes |
| RA-07 | Expired unaccepted proposal | Rejected; fresh preview required |
| RA-08 | Source revision superseded | Rejected; no writes |
| RA-09 | Different current plan created | Old proposal rejected |
| RA-10 | Academic task changed | Stale proposal rejected |
| RA-11 | Availability changed | Stale proposal rejected |
| RA-12 | Commitment changed | Stale proposal rejected |
| RA-13 | New relevant session report | Stale proposal rejected |
| RA-14 | FA1 confirmation creates task | Stale proposal rejected |
| RA-15 | Proposed block start has passed | Rejected; no silent rescheduling |
| RA-16 | Duplicate successful request | Same accepted revision |
| RA-17 | Concurrent acceptance requests | No duplicate persistence |
| RA-18 | Concurrent generation and acceptance | Serialized or safely rejected |
| RA-19 | Concurrent input write and acceptance | No stale validation/write gap |
| RA-20 | Injected persistence failure | Complete transaction rollback |
| RA-21 | Protected block preservation | Same identity and interval |
| RA-22 | Progress already applied | No duplicate deduction |
| RA-23 | Repeated recovery cycle | Correct cumulative effort |
| RA-24 | Report against retained historical alias | No double counting |
| RA-25 | Saved-plan retrieval | Correct blocks and snapshot totals |
| RA-26 | FA3 consumer regression | Accepted plan remains consumable |
| RA-27 | Cancel confirmation | No acceptance request or mutation |
| RA-28 | Successful retry after expiry | Original result; no extra revision |
| RA-29 | Concurrent different-student operations | Ownership isolation preserved |
| RA-30 | No-op proposal | No redundant revision |

These are planned verification requirements, not executed test results.

SQLite and mocked browser tests cannot independently establish
PostgreSQL concurrency guarantees.

The locking, duplicate-acceptance and rollback requirements require
dedicated real PostgreSQL integration tests.

## 8. Implementation sequence

M9.6.1 - Acceptance contract and architectural safety analysis.

M9.6.2 - Proposal identity, evidence fingerprints, coherent reads
and shared transaction-locking foundation.

M9.6.3 - Accepted-plan composition, snapshot consistency and
progress lineage.

M9.6.4 - Transactional persistence, acceptance receipts,
idempotency and concurrency safety.

M9.6.5 - Authenticated recovery-acceptance HTTP contract.

M9.6.6 - Explicit student confirmation in the existing React UI.

M9.6.7 - Real PostgreSQL integration and repeated recovery cycles.

M9.6.8 - Full regression verification.

M9.6.9 - Documentation, model traceability and Git checkpoint.

Each stage requires a separately reviewed implementation and
appropriate validation before proceeding.

## 9. Architectural boundaries

Maintain the existing four-layer modular-monolith architecture.

Reuse the existing FA2 scheduling policies, domain models,
authentication, repository contracts and database session lifecycle
where compatible with the acceptance invariants.

Keep acceptance orchestration distinct from the read-only recovery
calculation.

Do not redesign the student interface as part of this backend
foundation work.

Do not claim that the Visual Paradigm models have been updated or
approved until those activities have actually occurred.

## 10. Outstanding design decisions

The following must be finalized and tested before enabling acceptance:

- Canonical evidence and proposal serialization format.
- Signing-key configuration and token lifecycle.
- Scheduling lead time and token expiration policy.
- Acceptance receipt persistence schema.
- Retained-session lineage and historical report alias behaviour.
- Recovery snapshot compatibility and explanation presentation.
- Exact scope of shared locking across FA1 and FA2 mutation paths.
- Handling of stale requests and retry response contracts.

The proposed design remains subject to source review, implementation
evidence, integration testing and formal team acceptance.

## 11. Implementation disposition - November 25, 2026

Sections 1-10 preserve the original acceptance design.
The proposed HTTP boundary and outstanding decisions above
describe the earlier design checkpoint, not current source status.

| Design decision | Implemented disposition |
| --- | --- |
| Evidence identity | Versioned canonical evidence and proposal fingerprints |
| Proposal authenticity | Configured HMAC-SHA256 signing |
| Timing | Trusted server evaluation, five-minute validity and six-minute scheduling floor |
| Confirmation | Explicit React confirmation and strict HTTP confirmation field |
| Composition | Complete plan with protected and newly allocated sessions |
| Persistence | Atomic effort reconciliation, plan update and new revision |
| Receipt | Token digest and acceptance timestamp within revision snapshot |
| Lineage | Validated retained-session aliases and canonical reports |
| Retry | Original accepted revision returned on exact successful retry |
| Concurrency | Shared student-row lock across relevant cooperating mutations |
| Compatibility | Existing persisted-plan retrieval and academic task contracts |

M9.6.8 validation passed at `f404e88`, including the real PostgreSQL
acceptance suite and an actual browser-to-database journey.

The RA-01 through RA-30 table remains the design verification
catalogue. The executed evidence is grouped by requirement in
the completion record rather than claiming that every RA case
was separately rerun in PostgreSQL or a live browser.

No new acceptance-specific database migration was introduced.
Manual overrides, autonomous recovery and production hardening
remain separate capabilities.

See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md)
and [API contract matrix](API_CONTRACT_MATRIX.md).

Formal requirements, model and team acceptance remain pending.

## 12. Elaboration corrective disposition - December 7, 2026

The original M9.6.1B design contract and subsequent M9.6.8
implementation disposition remain preserved above.

The following corrections extend the existing acceptance
design without replacing its architectural approach.

### Historical planning evidence - TIM-311

HistoricalStudyPlanRevisionResponse extends
PersistedStudyPlanResponse.

The existing response adapter serializes the selected
historical revision and its original persisted generation
snapshot.

The archived priority explanations, evaluation timestamp,
allocations and study blocks are made available for read-only
inspection. Historical priorities are not recalculated.

Legacy revisions without generation snapshots explicitly
indicate that explanation evidence is unavailable.

The Study Plan History interface presents these stored
planning details without accepting a recovery proposal or
modifying academic progress.

### Temporal session reporting - TIM-312

New study-session reports must satisfy:

    session_end <= reported_at <= current_server_time

The historical session must already have ended.

The repository validates temporal eligibility using the
canonical archived interval and trusted UTC server time
before inserting a new report.

Invalid reports return HTTP 422 without recording progress
or applying remaining-effort changes.

Existing exact retries remain idempotent, and conflicting
reports remain prohibited.

### Acceptance request protection - TIM-313

The recovery acceptance endpoint uses a dedicated
RecoveryAcceptanceRoute to sanitize request-validation
failures.

Malformed requests return predefined HTTP 422 validation
messages with Cache-Control: no-store.

The response excludes submitted proposal tokens, raw request
values, untrusted validation field names and exception context.

Malformed requests do not execute the acceptance operation
or invoke its persistence coordinator.

This protection is scoped to the acceptance route. It does
not replace the existing proposal-authenticity, ownership,
freshness, explicit-confirmation or transaction safeguards.

### Corrective verification

The three corrections passed their recorded targeted automated
validation. Historical retrieval and temporal reporting also
passed dedicated formal corrective retests.

See:

- [TIM-311 validation](../testing/TIM-311-historical-explanation-retrieval.md)
- [TIM-312 validation](../testing/TIM-312-temporal-report-validation.md)
- [TIM-313 validation](../testing/TIM-313-recovery-validation-redaction.md)
- [Current API contracts](API_CONTRACT_MATRIX.md)
- [Current model traceability](model-traceability.md)

The existing recovery design and verification catalogue are
retained. The corrective changes introduce no additional
database migration or public endpoint.

Consolidated integration verification, formal Test Case status
updates, model publication confirmation and release closure
remain separate outstanding matters.
