# TimeWise - Model-to-Code Traceability

**Project:** TimeWise | INFO 49635 - Computer Science Capstone

**Release:** Elaboration Release Candidate

**Last source review:** December 7, 2026

The current section supersedes implementation-status statements
in the historical Architectural Release records retained below.

The shared Visual Paradigm VPository remains authoritative for
formal requirements, architecture and detailed design models.
Source implementation, automated verification, model reconciliation
and formal acceptance are separate evidence categories.

## Current Elaboration Traceability

### 1. Software System Architecture

TimeWise retains its four-layer modular-monolith architecture.
The four functional areas represent logical responsibilities,
not independently deployed microservices.

| Logical layer | Responsibilities | Source location |
| --- | --- | --- |
| UI | Student navigation, intake, planning, revision history, progress reporting, recovery, analytics, recommendations and authentication | `frontend/src/` |
| Application Logic | HTTP controllers, API schemas, use-case orchestration, application services and repository ports | `backend/app/api/v1/`, `backend/app/application/` |
| Domain | Academic concepts, scheduling rules, priority scoring, allocation, progress reconciliation, resource and effort-estimation concepts | `backend/app/domain/` |
| Infrastructure | Persistence, database lifecycle, migrations, transaction coordination, PDF extraction, embedding adapters and identity persistence | `backend/app/infrastructure/`, `backend/migrations/` |

FastAPI provides the HTTP boundary within Application Logic.
It is not a separate logical architecture layer.

Authentication verification and recovery proposal signing
are shared security responsibilities. Auth0 is an external
identity provider.

The authoritative top-level UML diagram is
Software System Architecture.

### 2. FA1 - Academic Intake

| Responsibility | Source correspondence |
| --- | --- |
| Academic intake interface | `frontend/src/pages/AcademicIntake.jsx` |
| Syllabus import interface | `frontend/src/components/SyllabusImport.jsx` |
| Course management | `backend/app/api/v1/courses.py`, `backend/app/application/intake/course_service.py` |
| Assessment management | `backend/app/api/v1/assessments.py`, `backend/app/application/intake/assessment_service.py` |
| PDF extraction | `backend/app/api/v1/syllabus.py`, `backend/app/infrastructure/pdf_text.py` |
| Syllabus interpretation | `backend/app/application/intake/syllabus_parser.py` |
| Confirmed assessment handoff | `backend/app/application/planning/assessment_inputs.py`, `backend/app/application/planning/task_factory.py` |

Courses and assessments are persisted and student-scoped.
Course deletion is implemented but restricted when confirmed
assessments or planned tasks prevent safe deletion.

Text-based syllabus PDF extraction produces reviewable
academic suggestions. Extraction does not automatically
confirm assessments or establish an accepted study plan.

Confirmed assessment handoff creates a deterministically
identified FA2 academic task.

Scanned-document OCR and unsupported document formats are
outside the verified implementation scope.

### 3. FA2 - Explainable Scheduling and Adaptive Recovery

| Responsibility | Source correspondence |
| --- | --- |
| Planning interface | `frontend/src/pages/TaskPriority.jsx` |
| Historical evidence presentation | `frontend/src/components/StudyPlanHistory.jsx` |
| Session reporting | `frontend/src/components/StudySessionProgress.jsx` |
| Recovery preview and confirmation | `frontend/src/components/StudyPlanRecoveryPreview.jsx` |
| Planning API client | `frontend/src/services/planningApi.js` |
| Persistent generation | `backend/app/api/v1/persistent_planning.py`, `backend/app/application/planning/persistent_planning.py` |
| Scheduling inputs | `backend/app/api/v1/scheduling_inputs.py` |
| Workflow orchestration | `backend/app/application/planning/planning_workflow.py`, `backend/app/application/planning/prioritize_tasks.py` |
| Priority calculation and ranking | `backend/app/domain/planning/priority_engine.py`, `backend/app/domain/planning/task_ranking.py` |
| Capacity and feasible allocation | `backend/app/domain/planning/capacity.py`, `backend/app/domain/planning/study_allocator.py` |
| Original generation snapshots | `backend/app/application/planning/planning_snapshot.py`, `backend/app/api/v1/persistent_planning_adapter.py` |
| Historical revision retrieval | `backend/app/api/v1/study_plan_revisions.py`, `backend/app/api/v1/study_plan_revisions_schemas.py` |
| Persistent session reports | `backend/app/api/v1/session_reporting.py`, `backend/app/infrastructure/repositories/study_session_report_repository.py` |
| Recovery orchestration | `backend/app/application/planning/recovery_orchestration.py`, `backend/app/application/planning/recovery_workflow.py` |
| Proposal authentication and freshness | `backend/app/application/planning/recovery_proposal_token.py`, `backend/app/application/planning/recovery_proposal_freshness.py`, `backend/app/application/planning/recovery_token_issuance.py` |
| Explicit recovery acceptance | `backend/app/api/v1/recovery_preview.py`, `backend/app/application/planning/recovery_acceptance_composition.py`, `backend/app/infrastructure/recovery_acceptance.py` |
| Plan persistence and revision history | `backend/app/infrastructure/repositories/study_plan_repository.py`, `backend/app/infrastructure/repositories/study_plan_revision_reader.py` |
| Transaction coordination | `backend/app/infrastructure/student_transaction_lock.py` |

The deterministic planning workflow ranks incomplete tasks,
considers available capacity and confirmed commitments,
allocates feasible study blocks and identifies unallocated effort.

Generated study plans and original planning explanations are
persisted. Subsequent generation preserves historical revisions.

Adaptive recovery previews are read-only. Explicit recovery
acceptance independently revalidates the proposal and persists
the accepted revision and reconciled remaining effort together.

Initial study-plan acceptance before persistence and manual
study-block adjustment remain outstanding requirements.

Autonomous recovery policies are not established by the
implemented student-initiated recovery workflow.

#### Elaboration corrective traceability

| Correction | Implemented behaviour | Model correspondence |
| --- | --- | --- |
| TIM-311 | HistoricalStudyPlanRevisionResponse inherits PersistedStudyPlanResponse. Original stored generation evidence is serialized and presented without recalculation. | UC47, API structural overview, Student Web Interface, behavioural overview and Study Plan History wireframe |
| TIM-312 | New reports are validated against the archived block end and trusted UTC server time before insertion. | UC47 reporting constraints, Persistence and Data Access, reporting controller and behavioural annotation |
| TIM-313 | RecoveryAcceptanceRoute sanitizes acceptance request-validation errors and returns HTTP 422 with Cache-Control: no-store. | UC47 acceptance constraints, API structural overview and behavioural annotation |

Historical retrieval preserves saved revisions. Legacy revisions
without original generation evidence explicitly indicate that
explanations are unavailable.

New session reports require the session to have ended and
must satisfy:

    session_end <= reported_at <= current_server_time

Invalid reports are rejected without persistence or application
of academic progress. Existing exact retries retain their
established idempotent semantics.

Malformed recovery acceptance requests do not execute the
acceptance operation or apply recovery changes. Validation
responses exclude submitted proposal tokens and raw validation
details.

The corrective requirements and design amendments have been
reconciled during Elaboration. The updated wireframe replacement
was reported complete by the FA2 owner.

VPository publication and formal approval remain separate
verification matters.

Supporting documentation:

- [Historical explanation validation](../testing/TIM-311-historical-explanation-retrieval.md)
- [Temporal reporting validation](../testing/TIM-312-temporal-report-validation.md)
- [Recovery validation protection](../testing/TIM-313-recovery-validation-redaction.md)
- [API contract matrix](API_CONTRACT_MATRIX.md)
- [FA2 wireframe inventory](../inception-reference/wireframes/FA2_WIREFRAMES.md)

### 4. FA3 - Student Experience and Analytics

| Responsibility | Source correspondence |
| --- | --- |
| Dashboard and home overview | `frontend/src/pages/Dashboard.jsx`, `frontend/src/pages/MainDashboard.jsx` |
| Analytics client | `frontend/src/services/analyticsApi.js` |
| Study-time, adherence, recovery notice, heatmap and streak metrics | `backend/app/api/v1/analytics.py` |
| Reminder preference persistence | `backend/app/api/v1/reminder_preferences.py`, `backend/app/infrastructure/models/reminder_preference.py` |
| In-app reminders | `frontend/src/components/StudyReminderBanner.jsx`, `frontend/src/services/reminders.js` |
| FA3 browser verification | `frontend/e2e/fa3-dashboard.spec.js`, `frontend/e2e/fa3-home.spec.js`, `frontend/e2e/fa3-analytics.spec.js`, `frontend/e2e/fa3-reminders.spec.js`, `frontend/e2e/fa3-responsive.spec.js` |

Analytics endpoints and persisted reminder preferences are
implemented in source.

The activity-heatmap endpoint is implemented but is not yet
presented in the React interface. Planned-versus-completed
trend views (TIM-31) remain outstanding.

Study-time consumption is calculated from estimated effort
minus remaining effort.

The activity-heatmap API derives its actual-minute field from
elapsed scheduled blocks rather than confirmed session reports.
The study-streak calculation uses scheduled study-block dates.

These metrics must not be presented as direct measurements
of confirmed completed study-session effort.

In-app reminder functionality does not establish external
notification delivery.

Formal FA3 model review and acceptance remain the responsible
functional-area owner's concern.

### 5. FA4 - Personalization and Learning Resources

| Responsibility | Source correspondence |
| --- | --- |
| Resource request interface | `frontend/src/pages/ResourceRequest.jsx` |
| Recommendation client | `frontend/src/services/resourceApi.js` |
| Recommendation and feedback APIs | `backend/app/api/v1/resources.py` |
| Recommendation orchestration | `backend/app/application/resources/recommend_resources.py`, `backend/app/application/resources/record_feedback.py` |
| Ranking strategies | `backend/app/application/resources/ranking.py`, `backend/app/application/resources/embedding_ranking.py`, `backend/app/application/resources/hybrid_ranking.py` |
| Embedding adapter and fallback configuration | `backend/app/infrastructure/fastembed_embedder.py`, `backend/app/infrastructure/resource_ranking.py` |
| Personalized effort-estimate API | `backend/app/api/v1/effort_estimates.py` |
| Estimation application logic | `backend/app/application/estimation/` |
| Effort-history retrieval | `backend/app/infrastructure/repositories/effort_history_reader.py` |

Recommendation functionality supports keyword and hybrid
semantic ranking, with keyword fallback when the embedding
model cannot load.

The personalized effort-estimation endpoint is read-only.
It does not automatically replace a student's task estimate.

The reviewed frontend does not contain an identified consumer
of the effort-estimation response. Backend implementation
must therefore be distinguished from a completed student-facing
estimation workflow.

Effort-history data is derived from confirmed study-session
reports and associated task and revision information.
Completed minutes bounded by planned session duration are
not unrestricted measurements of actual elapsed study effort.

See [FA4 effort-estimator contract](FA4_EFFORT_ESTIMATOR_CONTRACT.md).

Formal FA4 model reconciliation and acceptance remain subject
to functional-area owner review and integrated verification.

### 6. Shared Identity, Security and Persistence

| Responsibility | Source correspondence |
| --- | --- |
| Student authentication | `backend/app/api/v1/auth.py` |
| Explicit account provisioning | `backend/app/api/v1/account.py` |
| Provider-neutral token verification | `backend/app/security/oidc_tokens.py` |
| Auth0 configuration | `backend/app/security/auth0_config.py` |
| External identity mapping | `backend/app/infrastructure/repositories/external_identity_repository.py` |
| Student registration | `backend/app/infrastructure/repositories/student_registration_repository.py` |
| Frontend authentication | `frontend/src/services/AuthContext.jsx`, `frontend/src/services/authClient.js` |
| Sign-in, sign-up and callback screens | `frontend/src/pages/Login.jsx`, `frontend/src/pages/AuthCallback.jsx`, `frontend/src/pages/Logout.jsx`, `frontend/src/components/RequireAuth.jsx` |
| Frontend account registration client | `frontend/src/services/accountApi.js` |
| Database lifecycle | `backend/app/infrastructure/database.py` |
| ORM persistence | `backend/app/infrastructure/models/`, `backend/app/infrastructure/repositories/` |
| Database migrations | `backend/migrations/` |

Verified external identities resolve to internal student UUIDs.
Protected functional-area APIs do not implicitly register
unknown users. Explicit account creation is controlled by
the dedicated registration endpoint and configuration.

Local-demo authentication remains restricted to development.
The unauthenticated demonstration planning endpoint is not
mounted in ordinary OIDC configurations.

Persistence covers students, courses, assessments, academic
tasks, availability, commitments, study plans, study blocks,
historical revisions, archived revision blocks, confirmed
session reports, external identities, registration events,
reminder preferences, learning resources and feedback.

The three FA2 corrective implementations introduce no new
database migration.

### 7. Deployment and Verification Boundary

The reviewed local runtime consists of React/Vite and FastAPI
host processes connected to a Compose-managed PostgreSQL
database. Auth0 supplies external identity services when
OIDC mode is configured.

Public cloud deployment and production operational readiness
are not established by this source review.

The three FA2 corrective implementations have passed their
recorded targeted automated validation. Historical evidence
retrieval and temporal reporting have also passed dedicated
formal corrective retests.

Consolidated integration validation, final Test Case status
updates, pull-request review and corrective release closure
remain outstanding.

Historical test totals describe different execution scopes
and must not be added together into a new passing total.

Outstanding implementation or requirements boundaries include
initial plan acceptance, manual block adjustment and the
FA2-to-FA4 effort-history measurement limitation.

Independent-user acceptance and formal cross-FA model
approval remain separate responsibilities.

---

## Historical Architectural Release Traceability

The following material preserves the original Architectural
Release and M9 traceability records.

Implementation-status statements, open checklists and source
baselines below describe their respective historical checkpoints.
Use the Elaboration section above for current implementation
correspondence.

> **S25 source/verification update (November 17):** This model-to-code table now reflects the FA1 assessment router and confirmation-to-FA2 task handoff. Local validation is recorded in [S25 validation](S25_VALIDATION_2026-11-17.md). Formal Visual Paradigm/model approval remains the FA owners responsibility.

> **M9 source/verification update (November 24, 2026):** FA2 historical revisions, persistent session reporting and read-only adaptive recovery previews are implemented on `feature/m9-fa2-adaptive-recovery`, based on `bde58f5` plus validated pending changes. This is source-to-model traceability evidence, not confirmation that the authoritative Visual Paradigm diagrams have already been updated or approved.

> **M9.6.2 foundation update (November 25, 2026):**
> Shared student transaction coordination, coherent evidence,
> authenticated recovery proposals and read-only freshness
> verification have completed scoped local technical validation.
> See [foundation validation](FA2_RECOVERY_FOUNDATION_VALIDATION.md).
> This records implementation evidence; formal VPository
> reconciliation and FA-owner approval remain outstanding.

> **Current M9.6.8 update (November 25, 2026):**
> Explicit recovery acceptance, transactional persistence and
> live FA2 integration have passed technical validation at `f404e88`.
> See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md).
> The earlier preview and foundation sections remain historical.
> Formal Visual Paradigm reconciliation remains pending.

**Project:** TimeWise | INFO 49635
**Reviewed:** November 17, 2026 (FA3/FA4 source reconciliation)
**Reference implementation:** clean `develop` at `de5af28eb0b6f81305e31d96d673d4ac5e4f12ea`; historical M8 source at `7a45b86`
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
| FA1 course management | FA1 structural overview | `backend/app/api/v1/courses.py`, `backend/app/api/v1/assessments.py`, `frontend/src/pages/AcademicIntake.jsx` | Courses and persistent assessments connected through authenticated React/API; edit persistence locally verified |
| FA1 assessment confirmation | FA1 structural overview and confirmation interaction | `backend/app/api/v1/assessments.py`, `backend/app/application/intake/assessment_service.py`, `backend/app/application/planning/task_factory.py`, `backend/tests/test_assessments_api.py` | Confirm endpoint creates deterministic FA2 task; backend handoff regression passed; owner sign-off pending |
| FA2 scheduling engine           | FA2 structural overview and scheduling interaction   | `backend/app/application/planning/`, `backend/app/domain/planning/`                                                                                                     | Implemented and tested                                                        |
| FA2 scheduling inputs           | FA2 interaction and persistence collaboration        | `backend/app/api/v1/scheduling_inputs.py`, `backend/app/infrastructure/repositories/scheduling_inputs_writer.py`                                                        | Backend implemented and integration-tested                                    |
| FA2 persistent study plans      | FA2 planning interaction                             | `backend/app/api/v1/persistent_planning.py`, `backend/app/application/planning/persistent_planning.py`, `backend/app/application/planning/planning_snapshot.py`           | Backend + React integrated, PostgreSQL and F5 recovery verified (PR #9)       |
| FA3 experience and analytics | FA3 structural overview and dashboard interaction | `frontend/src/pages/Dashboard.jsx`, `frontend/src/pages/MainDashboard.jsx`, `frontend/src/services/planningApi.js`, `frontend/e2e/fa3-*.spec.js` | Saved-data workload dashboard and heatmap connected; mocked browser cases passed; completed-session history/reminders deferred |
| FA4 recommendations | FA4 resource-request collaboration and behavioural views | `backend/app/api/v1/resources.py`, `backend/app/application/resources/`, `frontend/src/pages/ResourceRequest.jsx` | Keyword ranking and fallback connected; local PostgreSQL at FA4 migration head and feedback retrieval verified; semantic ranking and full acceptance pending |
| Student authentication boundary | Shared application/infrastructure architecture | `backend/app/api/v1/auth.py`, `backend/app/security/oidc_tokens.py`, `backend/app/security/oidc_runtime.py`, `backend/app/infrastructure/repositories/external_identity_repository.py` | Local demo and backend OIDC/token verification integrated (S24); real IdP and browser login remain pending |
| PostgreSQL persistence          | Infrastructure structural overview                   | `backend/app/infrastructure/models/`, `backend/app/infrastructure/repositories/`                                                                                        | Implemented                                                                   |
| Database migrations | Deployment and persistence model | `backend/migrations/`, `backend/alembic.ini` | Local `timewise_dev` verified at `a4f7c2e91b3d` on November 17; backed up before upgrade |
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
courses and assessments through authenticated APIs. Draft edits
persist across browser refreshes in the S25 local developer check.
The confirmation endpoint persists the confirmed assessment and
creates a deterministic, linked FA2 academic task; its regression
coverage passed. The full PDF upload/extraction use case remains
unimplemented, and independent/owner acceptance is still pending.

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

### Implemented FA3 source boundary

- `frontend/src/pages/Dashboard.jsx` loads `GET /api/v1/courses`, `GET /api/v1/scheduling-inputs/tasks` and `GET /api/v1/planning/plans/latest` through the existing `frontend/src/services/planningApi.js` client.
- `frontend/src/pages/MainDashboard.jsx` reuses the same data derivations for the home overview; it does not use a separate hardcoded course/task/plan fixture.
- The pages derive pending/overdue work, a priority queue using the latest saved explanations, today's scheduled blocks, and a seven-day local-time workload heatmap from saved block timestamps. Midnight-crossing blocks are split across local calendar days.
- Missing plan and partial API failures have explicit loading/error/empty/warning states. A stale saved-plan ranking can persist until the student regenerates a plan.
- `frontend/e2e/fa3-dashboard.spec.js` (9 cases), `fa3-home.spec.js` (4 cases) and `fa3-responsive.spec.js` (6 viewport cases) provide **19 defined mocked-API Playwright scenarios**. They are authored tests, **not a recorded passing run** in this checkpoint.

**Not implemented as persisted product data:** completed-session logs, longitudinal adherence/streaks, scheduled reminder delivery or reminder preference persistence. Treat the heatmap as *scheduled workload*, not completed activity. The FA3 structural and behavioural diagrams should reflect the real read-only client-side derivation and explicitly mark future analytics.

## 7. FA4 — Personalization and Recommendations

### Implemented FA4 source boundary

- `backend/app/api/v1/resources.py` exposes authenticated `POST /api/v1/resources/recommendations`, `POST /api/v1/resources/feedback` and `GET /api/v1/resources/feedback`.
- `backend/app/application/resources/recommend_resources.py` coordinates retrieval and fallback; `ranking.py` supplies a transparent `KeywordRankingStrategy` based on topic/description terms, optional student-owned course/task context, preferred format and difficulty.
- `backend/app/application/resources/record_feedback.py` and `backend/app/infrastructure/repositories/resource_feedback_repository.py` persist one feedback entry per student/resource.
- `backend/app/infrastructure/repositories/resource_catalog.py`, the learning-resource and feedback ORM models, and migration `a4f7c2e91b3d_add_fa4_learning_resources.py` supply a curated, seeded catalogue and storage tables.
- `frontend/src/pages/ResourceRequest.jsx` and `frontend/src/services/resourceApi.js` invoke these endpoints; resource results and feedback are no longer only static frontend examples.
- Backend verification specs include `backend/tests/application/test_recommend_resources.py` and `backend/tests/infrastructure/test_resources_http.py`.

**Current limits:** ranking is lexical rather than embeddings/ML; saved feedback does not yet modify future ranking; the optional notes field is accepted but not used in the current ranking policy. The November 17 local `timewise_dev` migration reached `a4f7c2e91b3d` with 43 catalogue resources; this is not production deployment. Live request → recommendation → feedback → refresh evidence remains to be collected. The FA4 collaboration, structural and behavioural models must identify the current ranker and planned semantic replacement separately.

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
- `external_identities` (S24 identity mapping; verified in migrated local `timewise_dev` November 17)
- `learning_resources` (FA4 curated resource catalogue; migration present)
- `resource_feedback` (FA4 per-student resource feedback; migration present)

Migration evidence:

- `backend/migrations/versions/ef9fd4944a4f_create_initial_academic_tables.py`
- `backend/migrations/versions/9dcaa9d51f03_add_fa2_scheduling_persistence_tables.py`
- `backend/migrations/versions/fd390b61a824_add_study_plan_result_snapshot.py`
- `backend/migrations/versions/61bb8a94db37_add_external_identity_mapping.py`
- `backend/migrations/versions/a4f7c2e91b3d_add_fa4_learning_resources.py`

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
shutdown disposal. The original S23 PostgreSQL row locking
serialized overlapping generation for one student. M9.6.2
extends this coordination to the cooperating FA1 and FA2
evidence mutations and recovery previews. This is not a
global database lock or proof of horizontal load capacity.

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

### November 17 source reconciliation (`develop` at `de5af28`)

| Check | Evidence and limitation |
| --- | --- |
| Backend regression | Isolated execution previously recorded **395 passed, 14 skipped**; skipped PostgreSQL-gated cases are not accepted/passed |
| FA3 browser specifications | Three added Playwright files with **19 defined mocked-API cases**; not executed in this documentation update |
| FA3 integration | Client code reads persisted courses/tasks/latest saved plan; live browser against PostgreSQL not newly demonstrated |
| FA4 integration | FastAPI routes, deterministic ranker/fallback, catalog repository, React client, saved feedback present in source |
| FA4 database migration | New `a4f7c2e91b3d` migration present; isolated SQLite verification reported earlier; **PostgreSQL application not demonstrated** |
| Final all-FA acceptance | Pending assessment handoff, FA3/FA4 live checks and consolidated evidence |
| Model evidence | Current Visual Paradigm/VPository revision and final model approval must be verified separately; `.vpp` is not part of this source dump |

This checkpoint **updates, but does not invalidate,** the historical M8 and S22–S24 evidence above. The source presence of a component, a passing isolated test, and a live PostgreSQL/browser demonstration are different evidence levels. See `docs/testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md` for the remaining execution matrix.

## 11. Open integration and modeling items

- [x] Verify the new M8 development proxy against running FastAPI.
- [x] Connect the Academic Intake page to persistent courses.
- [x] Connect scheduling inputs in the Study Plan page to
      persistent backend endpoints.
- [x] Generate and retrieve saved plans through the React UI.
- [x] Preserve saved explanations and allocation snapshots on recovery.
- [ ] Demonstrate *live* saved-input changes → same-plan-ID
      regeneration → subsequent F5 recovery (mock/backend covered).
- [x] Implement and locally verify historical revision access,
      persistent session reporting and read-only adaptive recovery previews.
- [x] Implement and locally validate explicit recovery acceptance,
      persistence, freshness and transaction/concurrency safety.
- [x] Verify the live browser-to-PostgreSQL recovery workflow.
- [ ] Implement manual study-block edits as a separate capability,
      if within scope.
- [ ] Reconcile M9 recovery behaviour and structural elements with the
      authoritative FA2 Visual Paradigm models and obtain review.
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

- [x] Integrate FA3 read-only course/task/saved-plan dashboard data and scheduled workload heatmap into the shared React code (November 17 source).
- [x] Integrate FA4 curated keyword retrieval, fallback, resource API and saved feedback into the shared FastAPI/React code (November 17 source).
- [ ] Execute and record the 19 new FA3 mocked Playwright cases and a new production frontend build.
- [ ] Run safe, approved FA4 PostgreSQL migration and resource request/feedback browser round-trip verification.
- [ ] Complete the FA1 assessment API/confirmation and confirmed-assessment-to-FA2 flow, or document its release limitation.
- [ ] Reconcile FA3/FA4 Visual Paradigm diagrams and final report claims with integrated services; source dump does not contain final VPository revision.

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

## Historical M9 FA2 recovery-preview traceability update

| Model responsibility | Implementation evidence | Verification boundary |
| --- | --- | --- |
| Student Web Interface | `StudyPlanHistory.jsx`, `StudySessionProgress.jsx`, `StudyPlanRecoveryPreview.jsx`, `planningApi.js` | History, confirmed reports, explicit preview requests, explanation states and invalidation verified in mocked browser tests |
| API and Use-Case Orchestration | `study_plan_revisions.py`, `session_reporting.py`, `recovery_preview.py`, `recovery_preview_schemas.py` | Authenticated historical access, reporting and recovery calculation |
| Historical planning evidence | `backend/app/application/planning/recovery_evidence.py` | Validates historical evidence used by recovery |
| Adaptive recovery orchestration | `backend/app/application/planning/recovery_orchestration.py` | Student-scoped evidence loading, compatibility checks and read-only orchestration |
| Adaptive scheduling workflow | `backend/app/application/planning/recovery_workflow.py` and FA2 scheduling domain | Effort reconciliation, protected capacity, prioritization and recovery allocation |
| Persistence and Data Access | Historical revision reader, session-report repository, scheduling-input repository and SQLAlchemy models/migrations | Real PostgreSQL report-to-preview integration at `d9e63f2a718b` |
| Proposal acceptance and plan replacement | Future application transaction and acceptance contract | Not implemented or validated by M9 preview |

The existing four-layer modular-monolith architecture remains unchanged. The recovery workflow uses existing application/domain boundaries and student-scoped repository access.

A confirmed report is a persistent operation. A recovery preview is a read-only calculation that protects historical and current planning data. Any future accepted recovery must be treated as an explicit, separately validated write operation.

The FA2 collaboration and interaction model should distinguish historical evidence retrieval, progress recording, recovery calculation, proposal review and future acceptance. Formal model reconciliation, VPository publication and team approval remain outstanding.

## Historical M9.6.2 - Recovery foundation traceability (November 25, 2026)

The following implementation responsibilities should be reconciled
with the existing Software System Architecture and detailed
Structural, Collaboration and Behavioural Overviews.

| Logical layer / responsibility | Implementation reference |
| --- | --- |
| UI: read-only recovery presentation | `frontend/src/components/StudyPlanRecoveryPreview.jsx`, `frontend/src/services/planningApi.js` |
| Application Logic: authenticated preview HTTP boundary | `backend/app/api/v1/recovery_preview.py`, `recovery_preview_schemas.py` |
| Application Logic: authoritative evidence collection | `backend/app/application/planning/recovery_orchestration.py` |
| Application Logic: canonical evidence fingerprint | `backend/app/application/planning/recovery_fingerprint.py` |
| Application Logic: computed-proposal fingerprint | `backend/app/application/planning/recovery_proposal_fingerprint.py` |
| Application Logic: authenticated token codec | `backend/app/application/planning/recovery_proposal_token.py` |
| Application Logic: issuance and freshness verification | `backend/app/application/planning/recovery_token_issuance.py`, `recovery_proposal_freshness.py` |
| Security/configuration support | `backend/app/security/recovery_token_config.py` |
| Domain: recovery classification, effort, ranking and allocation | Existing recovery triage, effort, workflow and deterministic planning components |
| Infrastructure: shared transaction coordination | `backend/app/infrastructure/student_transaction_lock.py` |
| Infrastructure: current-plan and revision reads | `backend/app/infrastructure/repositories/study_plan_revision_reader.py` |

### Shared transaction boundary

The authenticated preview controller obtains the student row lock
before collecting evidence. The same helper is used by persistent
plan generation, three scheduling-input mutation endpoints,
session-report submission, course saving and the three assessment
mutation endpoints.

The preview then collects the current saved-plan and revision
identity, validated historical generation evidence, current
academic inputs and confirmed session reports. It computes the
proposal and optionally signs its fingerprints before releasing
the transaction.

The future acceptance collaboration must acquire the same lock,
authenticate the proposal, reconstruct and verify its evidence,
compose the accepted plan, persist progress and revision history,
and store a durable receipt in one transaction.

Only the foundation operations are implemented at this checkpoint.
Accepted-plan composition and acceptance persistence are planned.

### Modeling constraints

- Retain the existing four logical architectural layers.
- Model the fingerprinting and token responsibilities at the
  application/security boundary, not as academic domain entities.
- Show the shared student-lock transaction in the relevant
  interaction models.
- Distinguish implemented read-only preview/freshness operations
  from the future acceptance write operation.
- Preserve the formal Domain Model's conceptual responsibilities.
- Reconcile the authoritative Visual Paradigm models separately;
  this Markdown traceability update is not a VPository commit.

## M9.6 final FA2 traceability - November 25, 2026

This section supersedes earlier FA2 implementation-status labels,
without changing the historical verification evidence.

| Model responsibility | Implementation correspondence |
| --- | --- |
| Student Web Interface | StudyPlanHistory, StudySessionProgress, StudyPlanRecoveryPreview, TaskPriority and planningApi |
| API and Use-Case Orchestration | Authenticated preview and acceptance contracts in recovery_preview.py and recovery_preview_schemas.py |
| Application Logic | Recovery orchestration, canonical fingerprints, authenticated proposal references, freshness reconstruction and accepted-plan composition |
| Domain | Historical progress reconciliation, protected capacity, deterministic prioritization and feasible allocation |
| Persistence and Data Access | recovery_acceptance.py, student_transaction_lock.py, study-plan and session-report repositories |
| Shared security | Authenticated student identity and configured HMAC-SHA256 proposal signing |
| FA3 consumer boundary | Existing latest-plan and current-task read contracts retained |

The formal architecture remains a four-layer modular monolith.
Recovery acceptance is not a separately deployed service.

### Interaction correspondence

1. Student selects a saved historical revision.
2. Student confirms session progress where required.
3. UI requests a read-only recovery preview.
4. Backend collects authoritative evidence under the student lock.
5. Backend returns explanations and an eligible signed proposal.
6. Student reviews and explicitly confirms acceptance.
7. Acceptance coordinator verifies ownership, receipts, freshness
   and temporal eligibility under the shared transaction lock.
8. Existing scheduling policies compose the complete accepted plan.
9. Repositories persist effort, schedule, revision and lineage.
10. Transaction commits before a successful response.
11. UI refreshes authoritative task and plan data.

Cancellation does not send an acceptance request.
Rejected acceptance does not replace the saved schedule.
An exact successful retry returns the original accepted result.

Real PostgreSQL and live browser verification passed.
No acceptance-specific database migration was introduced.

The native Structural, Collaboration and Behavioural Overviews
must be reconciled against these responsibilities. This document
does not claim a new VPository revision or formal model approval.

See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md).
