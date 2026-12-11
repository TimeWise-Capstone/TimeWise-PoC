# ADR-001 — Layered modular monolith for TimeWise

## Elaboration status clarification - December 7, 2026

The four-layer modular monolith described by this ADR is now
the implemented architectural approach in the reviewed source.

The logical layers remain:

- UI.
- Application Logic, including the FastAPI HTTP boundary.
- Domain.
- Infrastructure.

The four functional areas remain logical responsibilities,
rather than independently deployed microservices.

The source contains React/Vite interfaces, FastAPI controllers,
application services, domain policies, SQLAlchemy repositories,
PostgreSQL persistence and Alembic migrations.

The implementation has subsequently incorporated academic
document intake, persistent explainable planning, adaptive
recovery, analytics, resource recommendations, effort
estimation and configured Auth0 authentication.

These extensions do not replace the selected architectural
approach.

The original proposal and subsequent decision history below
are retained for provenance. Implementation correspondence
does not by itself establish formal approval of every UML
model or cross-FA contract.

Consult [Model-to-Code Traceability](model-traceability.md)
for current implementation correspondence.

Public cloud deployment and production readiness remain
separate verification matters.


**Date:** 2026-10-31  
**Status:** Proposed for team/Visual Paradigm review; **not yet approved**.  
**Related work:** TIM-37; TIM-176–179.

## Context

The Architectural Release requires a logical software architecture, detailed design/interaction models, deployment model, and a working integrated PSPI. The Inception source is React/Vite with static data; the project proposal selected FastAPI/PostgreSQL/AWS as working technical candidates. Integration risk and limited capstone time favour a modular monolith rather than four independent services.

**Specific Jira constraint (TIM-37):** classify the system, evaluate reference architectures including **Resource Allocation** and **Information Management**, assess candidate UI/Application Logic/Domain/Infrastructure layering, and create a Visual Paradigm **class diagram named exactly `Software System Architecture`**. Each major subsystem also needs a structural overview class diagram with high-level interfaces and dependencies. The option is explicitly a *working candidate*, not an approved decision.

## Proposed decision

One deployable FastAPI backend containing FA1–FA4 feature modules, one React/Vite frontend, one PostgreSQL persistence service. Logical layers:

| Layer | Responsibilities | Planned location | Not allowed |
| --- | --- | --- | --- |
| UI | Views, forms, display states, API invocation | `frontend/src/` | Direct SQL/database access, authoritative scheduling scores |
| Application Logic | Thin FastAPI controllers, authentication/authorization, validation, orchestration, transaction boundaries | `backend/app/api/` and `backend/app/modules/*/service.py` | Hidden hard-coded academic decisions in routers |
| Domain | Assessment rules, deterministic priority policy, scheduling/recovery constraints, ranking policy | `backend/app/domain/` and pure feature engines | Importing FastAPI, SQLAlchemy, network clients or AWS SDKs |
| Infrastructure | SQLAlchemy repositories, DB sessions, migrations, resource catalogue adapters, future S3 adapters and Auth0 tenant configuration | `backend/app/infrastructure/` | Owning business priority rules |

**API boundary:** Routes and Pydantic request/response schemas belong to Application Logic. They are separated as code packages, **not a fifth top-level UML layer**. Storage adapters implement interfaces required by application/domain services; actual source dependencies can point inward even where runtime calls go outward.

**FA modules:** FA1 intake/confirmation, FA2 scheduling/prioritization/recovery, FA3 workload/analytics, FA4 learning resources/personalization. The four FA modules are **logical subsystems** sharing an API and database process; do not deploy a microservice per area at the PoC stage.

**System classification:** Academic information management + decision support; reference architecture evaluation should explain data-management properties (validated records, ownership, persistence) and resource allocation properties (assigning limited study time among tasks). This is a recommendation for TIM-37 review, not a professor-approved taxonomy.

## Architectural constraints / cross-cutting decisions

- Only **student-confirmed** assessments are eligible for FA2; manual entry remains first-class and extraction is optional.
- FA2 deterministic scores must be explainable and testable independently of HTTP/database dependencies.
- Study blocks must respect availability, commitments and academic due dates; report capacity shortfalls instead of silently inventing time.
- User scoping must derive from validated identity (never trust client-supplied user IDs). Dev-auth is never represented as Auth0 authentication.
- FA4 lexical retrieval is a valid initial service but does **not** satisfy the longer-term ML/semantic requirement; future embedding evaluation remains planned.
- The UI stays monochrome, paper-like and accessible; backend work should not cause visual redesign.

## Alternatives considered

| Option | Benefit | Disadvantage | Decision |
| --- | --- | --- | --- |
| Layered modular monolith | Easy incremental integration; clear boundaries; manageable local testing | Needs discipline to prevent cross-FA coupling | **Proposed** |
| Four microservices | Independent deployment | Network, auth, operations and deployment overhead | Defer |
| SPA-only/local state | Very fast demo | Fails persistence, integration and authorization goals | Reject for Architectural Release |
| Full cloud-native AWS first | Cloud deployment evidence | Risks core vertical-slice delivery and costs | Model separately; stage later |

## Visual Paradigm requirements to reconcile

1. In the team's **existing shared VPository Design Model**, create or update the **`Software System Architecture` class diagram** exactly as specified in TIM-37.
2. Show the four logical layers, their high-level classes/subsystems and their allowed dependencies (do not submit the `.puml` reference as a replacement for VP).
3. Give FA1–FA4 separate subsystem structural overview **class** diagrams with exposed interfaces and internal responsibilities.
4. Link to accepted domain concepts and use cases; interactions should have matching sequence diagrams, and deployment should remain a separate UML Deployment Model.
5. Require team review and VPository commit before changing status from Proposed to Accepted; reflect real implementation changes in Jira and Capstone Report.

## Verification criteria

- M0: UI imported with unchanged source/assets; documentation identifies correct logical layer responsibilities.
- M1–M5: code review verifies controllers are thin, domain rules pure, data persisted and user scoped, FA APIs connected.
- M6: demonstrate real end-to-end scenario and diagram-to-code consistency.

---

## Implementation update — November 8, 2026

**Reference:** `e5f661a` on `feature/m7-persistent-academic-data`

**Review status:** Implementation evidence recorded. The original
architecture decision remains subject to team and Visual Paradigm
review; this update does not change its approval status.

### 1. Architecture realization

The implemented backend follows the proposed layered modular
monolith, with the following actual code locations:

| Logical layer                          | Implemented location                                    |
| -------------------------------------- | ------------------------------------------------------- |
| UI                                     | `frontend/src/`                                         |
| Application Logic — API                | `backend/app/api/v1/`                                   |
| Application Logic — services and ports | `backend/app/application/`                              |
| Domain                                 | `backend/app/domain/`                                   |
| Infrastructure                         | `backend/app/infrastructure/` and `backend/migrations/` |

The originally proposed `backend/app/modules/*/service.py`
structure was not adopted.

Application services are organized under
`backend/app/application/`, while domain concepts and
infrastructure adapters remain in their respective layers.

The API is an internal boundary of Application Logic, not
an additional top-level UML layer.

FA1–FA4 remain logical functional areas sharing a common
backend application. They are not independent microservices.

### 2. Implemented functional capabilities

**FA1 — Academic Intake**

The backend now includes academic course and assessment
domain concepts, student-scoped course persistence, and
assessment-confirmation application logic.

Authenticated course endpoints are implemented.

The full document-upload, PDF-extraction, confirmation and
persistent React intake workflow remains incomplete.

**FA2 — Scheduling and Recovery**

The deterministic scheduling workflow is implemented with:

- Academic task prioritization.
- Deadline, weight, remaining-effort, difficulty and
  capacity-pressure contributions.
- Student availability and confirmed commitments.
- Study-capacity calculation.
- Nonoverlapping study-block allocation.
- Persistent scheduling inputs.
- Study-plan generation, regeneration and retrieval.

The planning application services use repository abstractions;
the domain scheduling logic does not depend on HTTP transport
or SQLAlchemy.

**FA3 — Student Experience and Analytics**

React dashboard and analytics interfaces exist.

Complete integration with persistent student-scoped analytics
data remains pending.

**FA4 — Personalization and Recommendations**

The React resource-request interface exists.

An integrated embeddings-backed recommendation service,
persistent feedback and production personalization pipeline
are not established by the current implementation.

### 3. Persistence and student ownership

PostgreSQL persistence is implemented through SQLAlchemy
repositories and Alembic migrations.

The current database model includes students, courses,
assessments, academic tasks, availability windows,
commitments, study plans and study blocks.

Authenticated persistence endpoints enforce student
ownership using the configured development student identity.

This does not constitute production authentication.

### 4. Planning API distinction

TimeWise currently exposes two different planning workflows.

The demonstration endpoint:

`POST /api/v1/demo/planning/generate`

accepts supplied inputs and returns priority explanations,
allocations and study blocks without persisting the plan.

The persistent planning endpoints:

`PUT /api/v1/planning/plans/{plan_id}`

`GET /api/v1/planning/plans/{plan_id}`

operate on stored student-owned data and provide persistent
study-plan generation and retrieval.

The current persistent HTTP response contains the plan ID,
study blocks and total scheduled minutes. Full explanation
and allocation fields are not yet exposed through that
response.

The React integration of these persistent endpoints remains
in progress.

### 5. Local deployment realization

The current development topology is:

1. React/Vite running locally on port 5173.
2. A development proxy forwarding API requests to FastAPI.
3. FastAPI running locally on port 8000.
4. PostgreSQL 18 running through Docker on port 5432.
5. A persistent Docker named volume storing database data.

A Docker Compose configuration for PostgreSQL has been
prepared and validated.

Application Dockerfiles have not yet been introduced.
FastAPI and React currently run as host processes.

The existing PostgreSQL development container was verified as
running. On November 8, 2026, FastAPI and Vite were started
against that database. The authenticated Vite proxy returned
HTTP 200 and valid JSON from the persistent course API.
A direct unauthenticated API request returned HTTP 401.
Fresh-clone Compose-managed installation remains unverified.

No public AWS deployment has been verified.

### 6. Security limitation

Development authentication requires an explicit local-demo
configuration and a sufficiently long bearer token.

The Vite development proxy can attach that token server-side
for localhost requests without embedding it in React.

This arrangement is suitable only for a trusted local
development environment.

Production identity-provider authentication, public access
controls and operational hardening remain future work.

### 7. Verification evidence

As of November 8, 2026, reported development results include:

- Backend standard test suite: 279 passed, 12 skipped.
- PostgreSQL scheduling HTTP integration test: passed.
- React production build: passed.
- M8 frontend API-client syntax and exports: verified.
- Vite development proxy syntax: verified.
- PostgreSQL Docker Compose configuration: validated.
- Authenticated Vite proxy HTTP smoke test: passed (HTTP 200).
- Direct unauthenticated API request: rejected (HTTP 401).
- React-page persistence integration: pending.
- Fresh-clone setup on teammates' computers: pending.

These results demonstrate implementation progress but do
not establish formal acceptance of the Architectural Release.

### 8. Remaining architecture review

Before the architecture can be considered formally approved,
the team must:

- Reconcile the Software System Architecture diagram with
  the four logical layers and actual dependencies.
- Review subsystem structural overviews for FA1–FA4.
- Align detailed design collaborations and sequence diagrams
  with the implemented application and domain operations.
- Verify the Deployment Model against the actual runtime.
- Distinguish implemented components from planned services.
- Complete team review, Visual Paradigm VPository updates
  and relevant Jira documentation.

See `model-traceability.md` for the current implementation
mapping and outstanding integration items.

**Decision history:** The original October 31 proposal,
alternatives and verification criteria are preserved above.
This implementation update records subsequent evidence
without retroactively changing the original decision.

---

## Implementation evidence update — November 9, 2026 (PR #9)

The code implements the proposed layered modular-monolith structure
for the integrated FA2 planning slice. The API/application/domain/
infrastructure boundaries and PostgreSQL repositories are exercised
by the M8 tests and live browser workflow. M8 merged into `develop`
at `7a45b86` (PR #9), including persistent explanation snapshots,
React generation/recovery, and an illustrative architecture PNG at
`docs/TimeWise System Architecture Diagram V1.png`.

This **does not change this ADR's Proposed approval status** or
assert that the VPository Software System Architecture, structural
overviews, sequence diagrams, or deployment model have received
formal team/professor acceptance. FA1 assessment/PDF intake, FA3
live analytics, FA4 recommendations, and cloud deployment remain
unimplemented or unverified as complete end-to-end features.


---

## Implementation evidence update — November 12, 2026 (S22–S24)

The shared `develop` branch reached merge commit `7d92579` after
PR #13, containing S22 (PR #11), S23 (PR #12), and S24 (PR #13).
This records **implementation evidence** without changing the original
ADR's *Proposed* status or claiming formal VPository acceptance.

- **S22 — Database lifecycle:** `DatabaseEngineManager` owns an
  application-scoped lazy SQLAlchemy engine, providing per-request sessions
  and disposing of pooled connections at application shutdown. Pool sizing
  and replica capacity remain unmeasured.
- **S23 — Persistent planning concurrency:** PostgreSQL row locking on the
  existing student row serializes overlapping plan-generation transactions
  for the same student. It does not serialize unrelated input updates.
- **S24 — Shared security:** `get_current_student_id()` supports explicit
  local-demo authentication and backend `staging`/`production` OIDC token
  verification. `oidc_tokens.py` validates appropriately profiled JWT access
  tokens; `external_identities` maps trusted `(issuer, subject)` to an
  internal student UUID through lookup-only SQLAlchemy persistence.
  Migration `61bb8a94db37` was validated on isolated PostgreSQL
  `timewise_s23_test` but **not** applied to the protected `timewise_dev`.
- **Demo route:** The unauthenticated planning demonstration endpoint is
  mounted only in explicitly configured local-demo development.

**Verification:** S24 final local backend regression reported **354 passed,
14 skipped**, with 66 focused security tests passed and one dedicated
PostgreSQL identity test passed. This is not proof of a live OIDC provider,
frontend login, public hosting, horizontal scaling, or completed FA1/FA3/FA4.

**Diagram reconciliation:** Keep FA1–FA4 within the modular monolith; show
backend JWT verification and identity mapping as shared cross-cutting
application/infrastructure components, not a completed standalone login
service. Do not depict database row locking as a separate network service.
The updated illustrative overview is `docs/TimeWise Software System
Architecture V2.png`; the earlier M8 version remains available as V1.
Review the authoritative Visual Paradigm models separately.

## Implementation evidence update - November 25, 2026

M9.6.8 completed technical validation of core student-confirmed
FA2 adaptive recovery at `f404e88`.

The implementation preserves the existing layered modular monolith.
Read-only recovery calculation remains distinct from transactional
acceptance. Relevant FA1 and FA2 mutations cooperate through the
shared student-row lock.

Canonical evidence and proposal fingerprints support authenticated,
expiring proposal references and server-side reconstruction.

The acceptance coordinator reuses existing domain policies and
repositories. Durable receipts and retained-session lineage are
stored in existing revision snapshots rather than introducing a
separate proposal subsystem or acceptance-specific migration.

Real PostgreSQL verified locking, concurrent duplicate acceptance,
rollback, partial recovery and repeated progress reconciliation.
The actual React-FastAPI-PostgreSQL recovery journey passed.
Final regression recorded 1198 fresh passing cases.

This implementation evidence does not change the ADR's Proposed
approval status or establish formal Visual Paradigm acceptance.

See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md).
