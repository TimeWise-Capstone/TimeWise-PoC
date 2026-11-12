# TimeWise — Architectural Release Model-to-Code Traceability

**Project:** TimeWise | INFO 49635
**Reviewed:** November 12, 2026 (post-S24 merge)
**Reference implementation:** `develop` at `7d92579` (PR #13), retaining historical M8 source evidence at `7a45b86`
**Status:** Working traceability baseline; subject to team and Visual Paradigm review

## 1. Purpose and authoritative models

This document maps TimeWise's architectural design subjects to
their implementation and verification evidence.

It supports the Architectural Release requirements for:

- Software Architecture
- Detailed Design and Interaction Model
- Deployment Model
- Potentially Shippable Product Increment (PSPI)

The team's shared Visual Paradigm VPository is the authoritative
source for the formal UML models.

This document and the PlantUML files are supporting references,
not replacements for the graded Visual Paradigm artifacts.

A code implementation being present does not establish that its
corresponding UML diagram has been reviewed or approved.

## 2. Architectural classification and logical layers

TimeWise is implemented as a modular monolith with a React
frontend, a FastAPI backend, and PostgreSQL persistence.

The architectural direction combines:

- Academic information management: validated, student-owned
  academic records and persistent state.
- Resource allocation: assigning limited study time to competing
  academic tasks.
- Decision support: deterministic prioritization with
  explainable scoring factors.

These classifications remain subject to the team's formal
architecture review.

The formal architecture uses four logical layers.

| Logical layer     | Responsibilities                                                              | Implementation evidence                                                     |
| ----------------- | ----------------------------------------------------------------------------- | --------------------------------------------------------------------------- |
| UI                | Student pages, forms, visualization, API requests                             | `frontend/src/pages/`, `frontend/src/components/`, `frontend/src/services/` |
| Application Logic | HTTP boundary, validation, authorization, orchestration, application services | `backend/app/api/v1/`, `backend/app/application/`                           |
| Domain            | Academic rules, priorities, capacity, scheduling constraints                  | `backend/app/domain/`                                                       |
| Infrastructure    | Database models, repositories, migrations and persistence                     | `backend/app/infrastructure/`, `backend/migrations/`                        |

FastAPI's API packages are an internal boundary within
Application Logic, not a fifth top-level UML layer.

The four functional areas are logical subsystems; they are
not deployed as four independent microservices.

## 3. Software architecture traceability

The canonical top-level Visual Paradigm class diagram is:

`Software System Architecture`

The following table identifies implementation evidence and
the corresponding diagram responsibilities.

| Design subject                  | Visual Paradigm target                               | Implementation evidence                                                                                                                                                 | Current status                                                                |
| ------------------------------- | ---------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| Common UI shell                 | UI structural overview and system architecture       | `frontend/src/App.jsx`, `frontend/src/components/Layout.jsx`                                                                                                            | Implemented                                                                   |
| FA1 course management           | FA1 structural overview                              | `backend/app/api/v1/courses.py`, `backend/app/domain/academic/course.py`, `frontend/src/pages/AcademicIntake.jsx`                                                       | Course persistence and React integration implemented; assessment workflow pending |
| FA1 assessment confirmation     | FA1 structural overview and confirmation interaction | `backend/app/domain/academic/assessment.py`, `backend/app/application/intake/assessment_service.py`, `backend/app/infrastructure/repositories/assessment_repository.py` | Domain, service and persistence implemented; complete intake workflow pending |
| FA2 scheduling engine           | FA2 structural overview and scheduling interaction   | `backend/app/application/planning/`, `backend/app/domain/planning/`                                                                                                     | Implemented and tested                                                        |
| FA2 scheduling inputs           | FA2 interaction and persistence collaboration        | `backend/app/api/v1/scheduling_inputs.py`, `backend/app/infrastructure/repositories/scheduling_inputs_writer.py`                                                        | Backend implemented and integration-tested                                    |
| FA2 persistent study plans      | FA2 planning interaction                             | `backend/app/api/v1/persistent_planning.py`, `backend/app/application/planning/persistent_planning.py`, `backend/app/application/planning/planning_snapshot.py`           | Backend + React integrated, PostgreSQL and F5 recovery verified (PR #9)       |
| FA3 experience and analytics    | FA3 structural overview                              | `frontend/src/pages/Dashboard.jsx`, `frontend/src/pages/MainDashboard.jsx`                                                                                              | Prototype UI; live analytics integration pending                              |
| FA4 recommendations             | FA4 structural overview                              | `frontend/src/pages/ResourceRequest.jsx`                                                                                                                                | Prototype UI; recommendation service integration pending                      |
| Student authentication boundary | Shared application/infrastructure architecture | `backend/app/api/v1/auth.py`, `backend/app/security/oidc_tokens.py`, `backend/app/security/oidc_runtime.py`, `backend/app/infrastructure/repositories/external_identity_repository.py` | Local demo and backend OIDC/token verification integrated (S24); real IdP and browser login remain pending |
| PostgreSQL persistence          | Infrastructure structural overview                   | `backend/app/infrastructure/models/`, `backend/app/infrastructure/repositories/`                                                                                        | Implemented                                                                   |
| Database migrations             | Deployment and persistence model                     | `backend/migrations/`, `backend/alembic.ini`                                                                                                                            | Implemented; S24 migration validated in isolated PostgreSQL, not yet in `timewise_dev` |
| Development deployment          | Deployment Model                                     | `compose.yaml`, `.env.example`, `frontend/vite.config.js`                                                                                                               | Local browser/Vite, FastAPI, PostgreSQL startup and auth proxy verified       |

The implementation paths describe actual repository locations.
They are not a requirement to rename existing Visual Paradigm
packages or redraw approved modeling work.

## 4. FA1 — Academic Intake

### Implemented evidence

- `backend/app/domain/academic/course.py`
- `backend/app/domain/academic/assessment.py`
- `backend/app/application/intake/assessment_service.py`
- `backend/app/application/planning/assessment_inputs.py`
- `backend/app/api/v1/courses.py`
- `backend/app/api/v1/course_schemas.py`
- `backend/app/infrastructure/repositories/course_repository.py`
- `backend/app/infrastructure/repositories/assessment_repository.py`
- `frontend/src/pages/AcademicIntake.jsx`

The authenticated course API supports retrieving and saving
courses belonging to the configured student.

The assessment domain and application service support
confirmation and retrieving confirmed assessments for
planning-related application logic.

### Important boundary

The Academic Intake React page now loads and saves student-owned
courses through the authenticated API. Assessment candidates and
PDF selection remain prototype/local rather than a confirmed,
persisted intake workflow.

A complete PDF extraction, assessment confirmation, and
persistent frontend-to-backend intake workflow has not yet
been demonstrated.

The existence of assessment domain and persistence components
does not mean the complete FA1 use case is integrated.

### FA1-to-FA2 contract

`PlanningInputService` uses the
`ConfirmedAssessmentReader` abstraction to obtain confirmed
academic assessments.

Academic tasks that reference a source assessment require
that assessment to be confirmed and associated with the
correct course.

Manually entered academic tasks can exist without a source
assessment.

The formal FA1-to-FA2 interaction should distinguish this
application contract from the currently exposed HTTP APIs.

## 5. FA2 — Scheduling and Recovery

### Core domain and application components

| Responsibility                    | Code evidence                                                                                          |
| --------------------------------- | ------------------------------------------------------------------------------------------------------ |
| Planning orchestration            | `backend/app/application/planning/planning_workflow.py`                                                |
| Persistent planning orchestration | `backend/app/application/planning/persistent_planning.py`                                              |
| Task prioritization               | `backend/app/application/planning/prioritize_tasks.py`                                                 |
| Priority policy and explanations  | `backend/app/domain/planning/priority_engine.py`, `priority.py`, `task_ranking.py`                     |
| Study capacity                    | `backend/app/domain/planning/capacity.py`                                                              |
| Study-block allocation            | `backend/app/domain/planning/study_allocator.py`                                                       |
| Tasks and time constraints        | `backend/app/domain/planning/academic_task.py`, `availability.py`, `commitment.py`, `time_interval.py` |
| Generated plans and blocks        | `backend/app/domain/planning/study_plan.py`, `study_block.py`                                          |

The FA2 scheduling workflow:

1. Receives student-owned academic tasks and scheduling inputs.
2. Calculates available study capacity.
3. Subtracts confirmed commitments from availability.
4. Evaluates deadline, weight, remaining effort, difficulty
   and capacity-pressure factors.
5. Orders incomplete tasks deterministically.
6. Allocates feasible, nonoverlapping study blocks before
   academic deadlines.
7. Reports allocated and unallocated effort through the
   application workflow.

The domain scheduling logic is independent of FastAPI and
SQLAlchemy.

### Demonstration planning path

`POST /api/v1/demo/planning/generate`

Implementation:

- `backend/app/api/v1/planning_demo.py`
- `backend/app/api/v1/planning_adapter.py`

The demonstration request provides its own planning inputs.
The React Study Plan page now uses persistent planning for its normal
generation workflow, not this demonstration endpoint.

The response includes priorities, explanation contributions,
task allocations, study blocks and scheduled minutes.

This endpoint does not authenticate the student or persist
the generated study plan.

### Persistent planning path

`PUT /api/v1/planning/plans/{plan_id}`
`GET /api/v1/planning/plans/{plan_id}`
`GET /api/v1/planning/plans/latest`

Implementation:

- `backend/app/api/v1/persistent_planning.py`
- `backend/app/application/planning/persistent_planning.py`
- `backend/app/infrastructure/repositories/scheduling_inputs_repository.py`
- `backend/app/infrastructure/repositories/study_plan_repository.py`

This workflow loads saved student-owned inputs, runs the
deterministic scheduler, and persists the generated plan.

Regeneration using the same plan ID replaces its associated
saved study blocks within the database transaction.

The persistent HTTP response now includes:

- Plan ID, scheduled study blocks and total scheduled minutes
- `evaluated_at`, `priorities`, `allocations` and `explanation_available`

Generation stores a versioned snapshot of original ranking
contributions and allocations alongside the study plan; retrieval
returns those saved reasons rather than recalculating them from
newer inputs. Legacy plans without snapshots can return
`explanation_available=false`. Regeneration atomically replaces the
plan blocks and snapshot in the same transaction.

### Persistent scheduling-input API

`backend/app/api/v1/scheduling_inputs.py` supports authenticated
create/update and list operations for:

- Academic tasks
- Study availability windows
- Student commitments

Student ownership is enforced in the API and persistence
boundaries.

### React integration status

The normal Study Plan workflow now calls the student-scoped
persistent planning API through `frontend/src/services/planningApi.js`.
`frontend/src/pages/TaskPriority.jsx` loads saved academic inputs,
generates/regenerates with `PUT`, recovers the latest plan on page
entry and refresh, displays historical explanations and blocks
generation with unsaved inputs or unresolved recovery failures.

`frontend/vite.config.js` remains a **localhost-bound,
development-only** authentication proxy. Playwright mocks passed
22 cases (2 older `@live` tests skipped); live React → FastAPI →
PostgreSQL generation and F5 recovery were separately demonstrated
on November 9. No production authentication or acceptance workflow
is implied.

### FA2 modeling responsibility

The FA2 Structural Overview should represent the domain
concepts and responsibilities consistent with the accepted
Domain Model and Detailed Design.

The FA2 Collaboration Overview and sequence diagrams should
show the appropriate operations across application services,
domain objects and repository abstractions.

Do not introduce implementation classes into the formal
Domain Model merely because they exist in the backend.

Reconcile the collaboration messages, operation signatures,
and object responsibilities with the actual implemented flow.

## 6. FA3 — Student Experience and Analytics

Current frontend evidence:

- `frontend/src/pages/MainDashboard.jsx`
- `frontend/src/pages/Dashboard.jsx`
- `frontend/src/components/Layout.jsx`

The prototype provides a student dashboard and analytics
interface.

The current source contains demonstration/static data and
local interface behavior.

A complete live, student-scoped analytics service and
persistent dashboard integration are not yet verified.

The FA3 structural overview should distinguish the intended
analytics responsibilities from the current prototype.

## 7. FA4 — Personalization and Recommendations

Current frontend evidence:

- `frontend/src/pages/ResourceRequest.jsx`

The existing interface demonstrates resource requests,
suggestions and feedback interactions using prototype data.

A production recommendation pipeline, embeddings-backed
retrieval, persisted feedback and personalized ranking are
not established by the current code snapshot.

These capabilities should remain marked as planned until
implemented and tested.

## 8. Persistence and student identity

### Database tables

The tracked Alembic migrations establish these tables:

- `students`
- `courses`
- `assessments`
- `academic_tasks`
- `availability_windows`
- `commitments`
- `study_plans`
- `study_blocks`
- `external_identities` (S24 identity mapping; migration not yet applied to `timewise_dev`)

Migration evidence:

- `backend/migrations/versions/ef9fd4944a4f_create_initial_academic_tables.py`
- `backend/migrations/versions/9dcaa9d51f03_add_fa2_scheduling_persistence_tables.py`
- `backend/migrations/versions/fd390b61a824_add_study_plan_result_snapshot.py`
- `backend/migrations/versions/61bb8a94db37_add_external_identity_mapping.py`

Infrastructure evidence:

- `backend/app/infrastructure/database.py`
- `backend/app/infrastructure/orm_base.py`
- `backend/app/infrastructure/models/`
- `backend/app/infrastructure/repositories/`

### Authentication and ownership

`backend/app/api/v1/auth.py` preserves the configured local-demo bearer token
only in `development` + `local-demo`. In `staging`/`production` + `oidc`,
it verifies trusted JWT access tokens and resolves a registered external
`(issuer, subject)` through `external_identities` to the existing student UUID.
Unsupported combinations fail closed; unknown identities are denied without
self-provisioning. Protected APIs continue student-scoped data access.

The verifier and database mapping are implemented and tested, but no real
identity provider, frontend PKCE flow, account-linking/provisioning service,
or public deployment has been integrated. The unauthenticated demonstration
planning route is registered only with explicit local-demo settings.

**Shared infrastructure (S22/S23):** `DatabaseEngineManager` provides lazy,
application-scoped pooled engine ownership with per-request sessions and
shutdown disposal. PostgreSQL row locking serializes overlapping plan
generation for the same student; it does not lock all other academic input
mutations or prove horizontal load capacity.

## 9. Deployment Model traceability

### Current local-development topology

```text
Student browser
      |
      v
React / Vite development server
127.0.0.1:5173
      |
      | /api reverse proxy
      v
FastAPI application
127.0.0.1:8000
      |
      | SQLAlchemy + psycopg
      v
PostgreSQL 18
Docker container, 127.0.0.1:5432
      |
      v
Persistent Docker named volume
```

Deployment configuration evidence:

- `compose.yaml`
- `.env.example`
- `frontend/vite.config.js`
- `backend/requirements.txt`
- `frontend/package.json`
- `docs/setup/LOCAL_DEVELOPMENT.md`
- `docs/setup/TROUBLESHOOTING.md`

Docker Compose configuration validation has passed.

The existing local PostgreSQL 18 container has been verified
as running with a persistent named volume.

On November 8, 2026, the existing-container development path
was exercised with FastAPI and Vite running locally. A request
through the Vite proxy returned HTTP 200 and valid JSON from
the persistent course endpoint backed by PostgreSQL. Fresh
Compose-managed installation on a teammate machine remains
unverified.

The current Docker configuration manages PostgreSQL only.
React and FastAPI run as host processes.

Do not show separate FastAPI or React application containers
as implemented deployment nodes.

A public AWS deployment remains a planned target, not a
verified running environment.

## 10. Verification evidence

Historical M8 checks reported November 9 after PR #9:

| Verification | Result and scope |
| --- | --- |
| Backend regression | 292 passed; 12 skipped (PostgreSQL-gated tests disabled in this run) |
| PostgreSQL S21.12S rollback-only HTTP workflow | Passed in the approved existing local DB; student isolation, snapshots, regeneration, and post-rollback data preservation verified |
| Frontend Vite production build | Passed |
| Playwright Chromium browser tests | 22 passed, 2 skipped (`@live` cases) |
| Authenticated Vite proxy | Passed HTTP 200 with demo token; direct API without bearer token rejected |
| Real React persistent generation and F5 recovery | Passed for one 120-minute development-student plan; its saved explanation was retrievable after refresh |
| Fresh-clone setup on other team computers | Not yet evidenced |
| Public cloud deployment | Not verified |

The S21.12S workflow used an outer transaction and rolled back
temporary records; it did **not** create a separate disposable
database. The subsequent browser smoke test did persist a plan
for the existing development student.

Skipped PostgreSQL tests are not treated as passed tests.

**S22–S24 additions, verified November 12:**

| Verification | Result and scope |
| --- | --- |
| S22 backend | 297 passed, 12 skipped; PostgreSQL read-only lifecycle checks passed |
| S23 backend | 298 passed, 13 skipped; dedicated isolated PostgreSQL locking test passed |
| S24 focused security tests | 66 passed |
| S24 full backend regression | 354 passed, 14 skipped; one nonblocking deprecation warning |
| S24 identity mapping PostgreSQL | One dedicated integration test passed against `timewise_s23_test`; transaction rolled back |
| S24 migration | `61bb8a94db37` applied and verified on `timewise_s23_test`, **not** `timewise_dev` |
| Integrated source | PRs #11, #12 and #13 included in `develop` at `7d92579` |
| Live IdP / public deployment | Not performed |

The verification results describe reported development checks,
not formal team acceptance or grading approval.

## 11. Open integration and modeling items

- [x] Verify the new M8 development proxy against running FastAPI.
- [x] Connect the Academic Intake page to persistent courses.
- [x] Connect scheduling inputs in the Study Plan page to
      persistent backend endpoints.
- [x] Generate and retrieve saved plans through the React UI.
- [x] Preserve saved explanations and allocation snapshots on recovery.
- [ ] Demonstrate *live* saved-input changes → same-plan-ID
      regeneration → subsequent F5 recovery (mock/backend covered).
- [ ] Implement missed-session adaptive recovery, manual block edits,
      and plan acceptance as separate capabilities, if within scope.
- [ ] Reconcile FA1–FA4 structural overviews with current code
      and clearly identify planned components.
- [ ] Reconcile FA2 Collaboration Overview and sequence diagrams
      with application/domain interactions.
- [ ] Validate the formal Deployment Model against the
      actual local runtime topology.
- [ ] Complete team review and VPository commits.
- [x] Refresh the illustrative architecture overview for S22 database
      lifecycle, S23 planning concurrency and S24 authentication; see
      `docs/TimeWise Software System Architecture V2.png`.
- [ ] Reconcile authoritative VPository architecture/deployment models with
      S22-S24 implementation and obtain team review.
- [ ] Establish live OIDC integration, trusted account provisioning,
      frontend PKCE login and a reviewed deployment migration before public use.
- [ ] Record outstanding integration and architectural risks.
- [ ] Verify the teammate setup instructions from a fresh
      development environment.

## 12. Jira and architecture references

- TIM-37 — Software Architecture
- TIM-176 — Scheduling Integration
- TIM-177 — Academic Intake Integration
- TIM-178 — Student Experience Integration
- TIM-179 — Recommendation Integration

Relevant local architecture references:

- `ADR-001-layered-modular-monolith.md`
- `ADR-002-digital-paper-ui.md`
- `m3-priority-policy.md`
- `docs/TimeWise Software System Architecture V2.png` (current illustrative overview)
- `docs/team/TimeWise_Architectural_Release_Team_Handoff.md`

Historical PlantUML sketches, where retained, are supporting
references, not an assertion that those `.puml` paths exist in this
repository snapshot. The authoritative graded UML remains in the
team's Visual Paradigm VPository; its current approvals and diagram
contents must be checked there.

## 13. Review and maintenance rule

Update this document whenever changes materially affect:

- Architecture boundaries
- Application-service responsibilities
- API contracts
- Domain operations
- Persistence schemas
- Student identity or authorization
- Deployment topology
- Verified implementation status

Preserve the distinction between implemented, tested,
frontend-integrated, planned and formally approved work.

A passing unit test or completed code milestone does not
automatically approve a corresponding Visual Paradigm diagram.
