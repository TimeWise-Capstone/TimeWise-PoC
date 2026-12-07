# TimeWise — API Contracts and Cross-Functional Integration Matrix

**Project:** TimeWise | INFO 49635 — Capstone Elaboration Release Candidate
**Document owner:** Nawaf (FA2 / software architecture and integration coordination)
**Reviewers:** Marcel (FA1), Nawaf (FA2), Rowan (FA3), Zain (FA4)
**Status:** Current source contracts reconciled for Elaboration; FA2 corrective validation recorded; consolidated integration verification and formal FA-owner sign-off pending.

**Historical November 17 baseline:** `develop` commit `0769ac63d77bf4587d22d3d8937fa482bc5c37a6`, plus changes on `fix/fa1-assessment-persistence-and-acceptance` (not yet merged).

**Local verification (November 17, 2026):** Backend 417 passed / 14 skipped; React production build passed; Playwright 43 passed (including 2 stateless live scheduler API checks). `timewise_dev` Alembic head `a4f7c2e91b3d`, with 43 seeded resources; FA1 edits survived browser refresh; resource feedback was retrievable. See [S25 validation record](S25_VALIDATION_2026-11-17.md).

**Historical M9 source and validation update (November 24, 2026):** The FA2 endpoint inventory now includes six additional historical-revision, session-reporting and recovery-preview operations on `feature/m9-fa2-adaptive-recovery`, based on `bde58f5` plus validated pending changes. Current M9 evidence is 753 standard backend passes, one separate real PostgreSQL recovery integration pass, 22 frontend API-client passes, 71 non-live Playwright passes and a successful production build. The November 17 baseline and verification above remain historical evidence, not current branch status.

**Historical M9.6.2 foundation update (November 25, 2026):**
The recovery-preview response now supports an optional
authenticated proposal token. The route inventory remains
26 application operations; no acceptance route has been added.
Shared student locking and read-only freshness verification
have passed scoped PostgreSQL integration and concurrency
tests. See [foundation validation](FA2_RECOVERY_FOUNDATION_VALIDATION.md).

**Historical M9.6.8 update (November 25, 2026):**
The validated FA2 feature-branch commit is
`f404e880e61ff27076c5da908051724df9dcc024`.
The acceptance endpoint and React confirmation workflow are
implemented. At that checkpoint the application inventory
was 27 operations, plus one conditional local-demo operation.

Final regression recorded 1198 fresh passing cases, a successful
production build and a separate successful live FA2 recovery
journey. See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md).

**Elaboration corrective update (December 7, 2026):**

The FA2 corrective branch `fix/fa2-elaboration-validation` contains
TIM-311 historical explanation retrieval, TIM-312 temporal reporting
validation and TIM-313 recovery acceptance validation protection.

All three corrections have passed their recorded targeted automated
validation. TIM-311 also passed its dedicated browser/API/PostgreSQL
formal retest, and TIM-312 passed its dedicated API/PostgreSQL formal
retest.

The FA2 contract amendments are documented in Sections 3.3.1 and 3.3.2.
These corrections do not introduce new public endpoints or database
schema changes.

Consolidated integration verification, final formal Test Case status
updates and corrective release closure remain pending.

The earlier validation records remain historical evidence.

A subsequent December 7 source review reconciled the registered
router inventory in Section 2 against the Elaboration application
source. The inventory is source-derived and is not a newly executed
runtime OpenAPI verification.

Cross-functional contract approval, live integrated acceptance
and consolidated regression verification remain outstanding.

**Repository location:** `docs/architecture/API_CONTRACT_MATRIX.md`
**Related Jira:** [TIM-225](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-225) · [TIM-226](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-226) · [TIM-38](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-38)

> **Evidence boundary:** The November 17 S25, November 24 M9 preview and November 25 M9.6.2 foundation records are historical. M9.6.8 establishes local technical validation of complete student-confirmed FA2 recovery, not formal approval, independent-user acceptance, public deployment or complete live cross-FA validation.

---

## 1. Purpose, scope, and architecture

This document identifies the HTTP contracts and internal integration boundaries used by TimeWise's four functional areas (FAs). It records which interfaces are implemented, how student identity and authorization are applied, how clients and other FAs consume the data, and which integrations remain proposed. It provides traceability evidence for TIM-225, TIM-226 and TIM-38 without replacing the approved UML diagrams or the API's generated OpenAPI specification.

TimeWise is a **four-layer modular monolith**, not four independently deployed microservices:

| Layer | Contract responsibility | Representative source |
| --- | --- | --- |
| User interface | React pages and typed-by-convention HTTP clients; no bearer tokens hard-coded into React | `frontend/src/pages/`, `frontend/src/services/planningApi.js`, `frontend/src/services/resourceApi.js` |
| Application logic | FastAPI controllers, Pydantic validation, use-case orchestration, authentication dependency, application-owned repository ports | `backend/app/api/v1/`, `backend/app/application/` |
| Domain | Deterministic priority, study capacity, allocation, academic and recommendation business rules | `backend/app/domain/` |
| Infrastructure | SQLAlchemy repositories and PostgreSQL persistence; application-scoped engine, request-scoped sessions and migrations | `backend/app/infrastructure/`, `backend/migrations/` |

**Primary protocol:** JSON over HTTP. Endpoints in this document use the `/api/v1` prefix unless marked otherwise.

**Routes are assembled in:** `backend/app/main.py`. Registered routers cover courses, assessments, syllabus extraction, scheduling inputs, persistent planning, revision history, session reporting, recovery preview and acceptance, analytics, reminder preferences, recommendations, effort estimates, account management and shared health. The unauthenticated demo router remains conditional on explicit local-demo development configuration.

**Diagram reference:** [TimeWise shared VPository publication](https://online.visual-paradigm.com/w/qpelfemc/vpp-publish/TimeWise-Capstone/timewise-capstone/). Relevant model subjects include **Software System Architecture — Team**, **API & Use-Case Orchestration — Structural Overview — Team**, **Student Web Interface — Structural Overview — Team**, **FA2 Scheduling & Adaptive Planning Domain Structural Overview**, and **Generate and Adapt an Explainable Study Plan** (Collaboration, Structural and Behavioural Overviews). Refer to the native VPository diagrams for authoritative model details; this file records their code-facing boundaries.

### Implementation-status vocabulary

- **Implemented (source):** Route and supporting code are present and registered in the applicable reviewed baseline. Current FA2 status includes the subsequent Elaboration corrective implementations; M9.6.8 remains historical technical validation evidence.
- **Connected (source):** a React client/page imports and calls the corresponding shared API function; this is not by itself a fresh live end-to-end test.
- **Available for reuse:** an existing API is available to another FA, even if that FA has not integrated it into its own user flow.
- **Partial / internal:** domain or application functionality exists but a complete public HTTP/UI workflow does not.
- **Planned / not registered:** no corresponding route is registered in the inspected application.

## 2. Registered HTTP endpoint inventory

**Always-registered application operations: 40** (9 FA1 + 16 FA2 + 8 FA3 + 4 FA4 + 3 shared).

This inventory is derived from the registered controllers in the
December 7 reviewed source. Framework documentation URLs and the
conditional demonstration operation are excluded. Registration
does not guarantee availability when authentication or database
configuration is missing.

Runtime OpenAPI comparison remains part of final integration
verification.

| FA / owner | Method | HTTP path | Request model / input | Response model | Source-visible status |
| --- | --- | --- | --- | --- | --- |
| Shared | `GET` | `/api/v1/health` | None | `HealthResponse` | Implemented; does not use student auth |
| FA1 / Marcel | `PUT` | `/api/v1/courses/{course_id}` | `course_id: UUID`; `SaveCourseRequest` | `CourseResponse` | Implemented; connected to Academic Intake |
| FA1 / Marcel | `GET` | `/api/v1/courses` | None | `list[CourseResponse]` | Implemented; shared consumer endpoint |
| FA1 / Marcel | `GET` | `/api/v1/courses/{course_id}` | `course_id: UUID` | `CourseResponse` | Implemented |
| FA1 / Marcel | `DELETE` | `/api/v1/courses/{course_id}` | `course_id: UUID`; no body | HTTP `204` / no body | Registered; removes course and its draft assessments; 409 when confirmed assessments or FA2 tasks exist (TIM-245) |
| FA1 / Marcel | `POST` | `/api/v1/syllabus/extract` | Raw `application/pdf` body (max 10 MB); no path IDs | `SyllabusExtractionResponse` (detected course code/name/term; candidates: title, weight, due date, due week, issues) | Registered; suggestions only, nothing persisted; the plan is the evaluation rows totalling 100%; 413/415/422 for oversized, wrong type, unreadable or scanned PDFs (TIM-23/24) |
| FA1 / Marcel | `GET` | `/api/v1/courses/{course_id}/assessments` | `course_id: UUID` | `list[AssessmentResponse]` | Registered; React-integrated in source |
| FA1 / Marcel | `PUT` | `/api/v1/courses/{course_id}/assessments/{assessment_id}` | UUID path IDs; `SaveAssessmentRequest` | `AssessmentResponse` | Registered; edit persistence fixed; regression and local refresh verified |
| FA1 / Marcel | `POST` | `/api/v1/courses/{course_id}/assessments/{assessment_id}/confirm` | UUID path IDs; no body | `ConfirmAssessmentResponse` | Registered; creates FA2 task on confirmation |
| FA1 / Marcel | `DELETE` | `/api/v1/courses/{course_id}/assessments/{assessment_id}` | UUID path IDs; no body | HTTP `204` / no body | Registered; rejects confirmed assessment deletion with 409 |
| FA2 / Nawaf | `PUT` | `/api/v1/scheduling-inputs/tasks/{task_id}` | `task_id: UUID`; `SaveAcademicTaskRequest` | `AcademicTaskResponse` | Implemented; connected to Study Plan |
| FA2 / Nawaf | `GET` | `/api/v1/scheduling-inputs/tasks` | None | `list[AcademicTaskResponse]` | Implemented; consumed by FA2/FA3/FA4 |
| FA2 / Nawaf | `PUT` | `/api/v1/scheduling-inputs/availability/{window_id}` | `window_id: UUID`; `SaveAvailabilityRequest` | `AvailabilityResponse` | Implemented; connected to Study Plan |
| FA2 / Nawaf | `GET` | `/api/v1/scheduling-inputs/availability` | None | `list[AvailabilityResponse]` | Implemented |
| FA2 / Nawaf | `PUT` | `/api/v1/scheduling-inputs/commitments/{commitment_id}` | `commitment_id: UUID`; `SaveCommitmentRequest` | `CommitmentResponse` | Implemented; connected to Study Plan |
| FA2 / Nawaf | `GET` | `/api/v1/scheduling-inputs/commitments` | None | `list[CommitmentResponse]` | Implemented |
| FA2 / Nawaf | `PUT` | `/api/v1/planning/plans/{plan_id}` | `plan_id: UUID`; `GeneratePersistentPlanRequest` | `PersistedStudyPlanResponse` | Implemented; connected to Study Plan |
| FA2 / Nawaf | `GET` | `/api/v1/planning/plans/latest` | None | `PersistedStudyPlanResponse` | Implemented; consumed by FA2/FA3 |
| FA2 / Nawaf | `GET` | `/api/v1/planning/plans/{plan_id}` | `plan_id: UUID` | `PersistedStudyPlanResponse` | Implemented |
| FA2 / Nawaf | `GET` | `/api/v1/planning/plans/{plan_id}/revisions` | `plan_id: UUID` | `StudyPlanRevisionsResponse` | Implemented; student-scoped revision history |
| FA2 / Nawaf | `GET` | `/api/v1/planning/revisions/{revision_id}` | `revision_id: UUID` | `HistoricalStudyPlanRevisionResponse` | Implemented; read-only historical revision |
| FA2 / Nawaf | `GET` | `/api/v1/planning/revisions/{revision_id}/reports` | `revision_id: UUID` | `StudySessionReportsResponse` | Implemented; student-scoped session reports |
| FA2 / Nawaf | `GET` | `/api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` | UUID path identifiers | `StudySessionReportResponse` | Implemented; retrieve individual report |
| FA2 / Nawaf | `PUT` | `/api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` | UUID path identifiers; `SubmitStudySessionReportRequest` | `StudySessionReportResponse` | Implemented; confirmed progress persistence and retry protection |
| FA2 / Nawaf | `POST` | `/api/v1/planning/revisions/{revision_id}/recovery/preview` | `revision_id: UUID`; `RecoveryPreviewRequest` | `RecoveryPreviewResponse` | Implemented; read-only calculation with optional signed proposal reference |
| FA2 / Nawaf | `POST` | `/api/v1/planning/revisions/{revision_id}/recovery/accept` | `revision_id: UUID`; `RecoveryAcceptanceRequest` | `RecoveryAcceptanceResponse` | Implemented; authenticated explicit acceptance and transactional persistence |
| FA4 / Zain | `POST` | `/api/v1/resources/recommendations` | `RecommendationRequestBody` | `RecommendationResultResponse` | Implemented; connected to Resource Request page |
| FA4 / Zain | `POST` | `/api/v1/resources/feedback` | `FeedbackRequestBody` | `FeedbackResponse` | Implemented; connected to Resource Request page |
| FA4 / Zain | `GET` | `/api/v1/resources/feedback` | None | `list[FeedbackResponse]` | Implemented; connected to Resource Request page |
| FA3 / Rowan | `GET` | `/api/v1/analytics/study-time-summary` | None | `StudyTimeSummaryResponse` | Registered; estimated, consumed and remaining effort summary |
| FA3 / Rowan | `GET` | `/api/v1/analytics/plan-adherence` | None | `PlanAdherenceResponse` | Registered; scheduled versus reconciled effort |
| FA3 / Rowan | `GET` | `/api/v1/analytics/recovery-notice` | None | `RecoveryNoticeResponse` | Registered; recovery-related indicators |
| FA3 / Rowan | `GET` | `/api/v1/analytics/activity-heatmap` | None | `ActivityHeatmapResponse` | Registered; scheduled and elapsed-block activity |
| FA3 / Rowan | `GET` | `/api/v1/analytics/study-streak` | None | `StudyStreakResponse` | Registered; scheduled study-date streaks |
| FA3 / Rowan | `GET` | `/api/v1/analytics/availability` | None | `AnalyticsAvailabilityResponse` | Registered; availability of saved task and plan data |
| FA3 / Rowan | `GET` | `/api/v1/analytics/reminder-preferences` | None | `ReminderPreferencesPayload` | Registered; saved or default preferences |
| FA3 / Rowan | `PUT` | `/api/v1/analytics/reminder-preferences` | `ReminderPreferencesPayload` | `ReminderPreferencesPayload` | Registered; persists student preferences |
| FA4 / Zain | `GET` | `/api/v1/effort-estimates/tasks/{task_id}` | `task_id: UUID` | `EffortEstimateResponse` | Registered; read-only effort suggestion; frontend consumption not established |
| Shared | `GET` | `/api/v1/account` | Authenticated identity | `AccountStatus` | Registered; checks internal account availability |
| Shared | `POST` | `/api/v1/account` | Authenticated identity | `AccountStatus` | Registered; configuration-controlled OIDC self-registration; demo mode confirms configured identity |

**Conditional development-only endpoint - excluded from the 40 above:**

| Method | HTTP path | Conditions | Contract and limitations |
| --- | --- | --- | --- |
| `POST` | `/api/v1/demo/planning/generate` | Registered only when `TIMEWISE_ENVIRONMENT=development` **and** `TIMEWISE_AUTH_MODE=local-demo` | `PlanningRequest` → `PlanningResponse`; processes supplied task/availability/commitment data, **does not authenticate**, does not verify assessment confirmation and **does not persist** plans. Not a production API. |

**Not registered as dedicated routes in this source snapshot:**

- FA1 OCR for scanned documents and non-PDF formats. Text-based syllabus PDF extraction into reviewable draft assessments is registered (`POST .../syllabus/extract`).
- A dedicated `/dashboard` backend route is not required by the current dashboard implementation. FA3 uses shared data APIs and its registered `/analytics` operations.
- FA2 manual study-block overrides, autonomous plan adjustment and separate persisted proposal-rejection endpoints. Explicit recovery acceptance is registered; cancelling confirmation requires no persisted rejection operation.
- Dedicated calendar-synchronization and external notification-delivery endpoints. Configured browser login and explicit account registration are implemented. Semantic ranking is an internal strategy behind the existing recommendation endpoint, not a separate public API.

**Route evidence:** `backend/app/main.py` and the registered modules under `backend/app/api/v1/`, including `analytics.py`, `reminder_preferences.py`, `account.py`, `effort_estimates.py`, `syllabus.py` and the existing academic, planning and resource controllers. A 404 from the demo route outside explicit local-demo configuration is intentional.

---

## 3. Data contracts and validation

### 3.1 FA1 — Academic courses

**Source:** `backend/app/api/v1/course_schemas.py`, `courses.py`.

| Model | Fields and constraints | Notes |
| --- | --- | --- |
| `SaveCourseRequest` | `code`: trimmed 1–32 characters; `name`: trimmed 1–200; `term`: trimmed 1–40 | Unknown fields are forbidden through shared `ApiSchema`. |
| `CourseResponse` | All save fields plus `id: UUID` | Represents a course owned by the authenticated student. |

**Behaviour:** `PUT` creates or updates a course using its path UUID; list/get only return the authenticated student's courses. Access to another student's ID is handled as not found. `frontend/src/pages/AcademicIntake.jsx` calls `listCourses()` and `saveCourse()` via `planningApi.js`.

`DELETE` removes an owned course together with its draft assessments (`CourseService.remove_course`). A course with a confirmed assessment or an FA2 academic task returns `409 Conflict`; another student's or a missing course returns `404`. `AcademicIntake.jsx` exposes this as **Remove Course** (with confirmation) only for courses without confirmed assessments.

### 3.1a FA1 — Assessment CRUD, confirmation and FA2 task handoff

**Source:** `backend/app/api/v1/assessment_schemas.py`, `assessments.py`; `backend/app/application/intake/assessment_service.py`; `backend/app/application/planning/task_factory.py`; `frontend/src/pages/AcademicIntake.jsx` and `frontend/src/services/planningApi.js`.

| Model | Request/response fields and validation |
| --- | --- |
| `SaveAssessmentRequest` | `title` trimmed nonblank 1–200 chars; timezone-aware `due_at`; decimal `weight_percent` 0–100; strict positive `estimated_effort_minutes`; strict `difficulty` 1–5. No client-settable `confirmed` field. |
| `AssessmentResponse` | All save fields plus `id: UUID`, `course_id: UUID`, `confirmed: bool` |
| `ConfirmAssessmentResponse` | All assessment response fields plus `planning_task_id: UUID` |

**Workflow:** An authenticated student lists, saves/updates, confirms or deletes unconfirmed assessments under a student-owned course. The `POST .../confirm` endpoint confirms the record, derives a deterministic task UUID through `planning_task_id_for(assessment.id)`, and creates a persisted FA2 `AcademicTask` when it does not already exist. The task includes `source_assessment_id`, course ID, confirmed title, deadline, weight, effort and difficulty. `remaining_effort_minutes` is initially set to the assessment's estimated effort. A repeated confirmation is intended to reuse the same task ID, not create another task.

**Errors:** Unknown/inaccessible course or assessment → 404; invalid fields → 422; editing or deleting a **confirmed** assessment → 409 Conflict. Successful deletion → 204 No Content. Authorization follows the shared student identity and course ownership boundary.

**S25 defect and verification:** The uploaded `develop` snapshot's `AssessmentService.update_assessment()` returned an updated object without calling the repository to persist it. The stabilization branch adds `save_for_student(student_id, updated)`. Backend regression tests passed and the user verified assessment edits remained after a browser refresh against the migrated local PostgreSQL database. This is local developer verification, not independent-user or FA-owner acceptance.

**Out of scope:** OCR for scanned PDFs and non-PDF formats. Text-based course outline PDFs are uploaded to `POST /api/v1/syllabus/extract`, which suggests the course (code, name, term) and its assessments; the student reviews them, the course is matched by code or created through `PUT /courses/{id}`, and assessments are saved as drafts through the existing assessment API. The assessment contract currently does not include the historical prototype's assessment `type` field (e.g. quiz/exam); any restoration is a separately reviewed product decision.

### 3.2 FA2 — Persistent scheduling inputs

**Source:** `backend/app/api/v1/scheduling_input_schemas.py`, `planning_schemas.py`, `scheduling_inputs.py`.

| Contract | Fields / validation | Return |
| --- | --- | --- |
| `SaveAcademicTaskRequest` | `course_id: UUID`; nonblank `title`; timezone-aware `due_at`; `weight_percent` decimal 0–100; strict positive `estimated_effort_minutes`; strict nonnegative `remaining_effort_minutes`; strict `difficulty` 1–5; optional `source_assessment_id: UUID` | `AcademicTaskResponse` adds `id` |
| `SaveAvailabilityRequest` | `interval: {start_at, end_at}` with aware timestamps and `end_at > start_at` | `AvailabilityResponse` adds `id` |
| `SaveCommitmentRequest` | Nonblank `title`; validated `interval`; `confirmed: bool` (default `false`) | `CommitmentResponse` adds `id` |

**Ownership:** The student UUID is taken from `get_current_student_id`, not a body-provided identifier. Write operations check the student record and reject inaccessible/invalid related IDs. Listing queries are student-scoped. Only confirmed commitments reduce study capacity in the planning logic.

**FA1/FA2 linkage:** A scheduling task references a `course_id`. An optional `source_assessment_id` must satisfy related-record/confirmation rules. The new FA1 assessment confirmation endpoint explicitly persists an FA2 task as part of its transaction; covered by backend regression tests; FA-owner review and independent acceptance remain pending.

### 3.3 FA2 — Persistent plan generation and retrieval

**Source:** `backend/app/api/v1/persistent_planning_schemas.py`, `persistent_planning.py`, `persistent_planning_adapter.py`; `backend/app/application/planning/persistent_planning.py`.

| Model | Contract |
| --- | --- |
| `GeneratePersistentPlanRequest` | Required timezone-aware `evaluated_at`; optional `max_block_minutes` default 60, strict positive integer |
| `PersistedStudyPlanResponse` | `plan_id: UUID`; `blocks: StudyBlockResponse[]`; nonnegative `total_scheduled_minutes`; optional `evaluated_at`; `priorities: RankedTaskResponse[]`; `allocations: TaskAllocationResponse[]`; `explanation_available: bool` |
| `StudyBlockResponse` | `id`, `task_id`, valid `interval`, positive `duration_minutes` |
| `RankedTaskResponse` | Positive `rank`, `task_id`, nonnegative `total_score`, nonnegative `available_minutes_before_deadline`, nonnegative `capacity_shortfall_minutes`, `contributions[]` |
| `PriorityContributionResponse` | Factor `deadline`, `weight`, `remaining_effort`, `difficulty`, or `capacity`; nonnegative points; nonempty reason |
| `TaskAllocationResponse` | `task_id`, `allocated_minutes >= 0`, `unallocated_minutes >= 0` |

**Example request** (illustrative values, not live student data):

```http
PUT /api/v1/planning/plans/11111111-1111-4111-8111-111111111111
Authorization: Bearer <configured-token>
Content-Type: application/json

{
  "evaluated_at": "2026-11-17T19:00:00Z",
  "max_block_minutes": 60
}
```

**Semantics:**

1. Uses **persisted** student-specific tasks, availability, and commitments. It does **not** accept an inline array of unsaved tasks as its persistent input.
2. Locks the student database row with PostgreSQL `SELECT ... FOR UPDATE` before input reads / plan replacement so overlapping same-student generations are serialized.
3. Computes priority/explanations, available capacity, nonoverlapping study blocks and allocations.
4. Persists the generated plan and the result/explanation snapshot before returning.
5. `GET /plans/latest` and `GET /plans/{plan_id}` return saved student-owned results; an absent or inaccessible plan returns 404.
6. A browser refresh restoring the most recent plan is saved-plan retrieval, not explicit adaptive recovery acceptance. Ordinary regeneration remains distinct; a progress guard rejects unsafe regeneration of a recovered plan with relevant unreconciled progress.

**FA3 consumer:** `GET /api/v1/planning/plans/latest` exposes the schedule, rankings and explanation availability required for current dashboard derivations. A missing plan is an expected empty-state condition, not evidence of a broken dashboard.

### 3.3.1 FA2 - Historical revision reporting and adaptive recovery preview

**Source:** `backend/app/api/v1/study_plan_revisions.py`, `session_reporting.py`, `recovery_preview.py`, `recovery_preview_schemas.py`, `backend/app/application/planning/`, and `frontend/src/components/{StudyPlanHistory,StudySessionProgress,StudyPlanRecoveryPreview}.jsx`.

**Historical revisions:** Revision discovery and detail endpoints are read-only and student-scoped. Historical block evidence is not replaced by later plan generation.

**TIM-311 - Historical planning evidence:** The historical revision detail endpoint, `GET /api/v1/planning/revisions/{revision_id}`, returns `HistoricalStudyPlanRevisionResponse`, which extends `PersistedStudyPlanResponse`.

| Historical response field | Contract |
| --- | --- |
| `plan_id` | Inherited study-plan UUID |
| `revision_id` | Selected historical revision UUID |
| `revision_number` | Saved revision number |
| `generated_at` | Nullable original generation timestamp |
| `snapshot_present` | Whether the original generation snapshot exists |
| `blocks` | Original archived study blocks |
| `total_scheduled_minutes` | Total duration of the archived blocks |
| `evaluated_at` | Nullable original planning evaluation timestamp |
| `priorities` | Original typed priority rankings and factor explanations |
| `allocations` | Original typed task allocation evidence |
| `explanation_available` | Whether historical explanation evidence is available |

The existing `study_plan_to_response` adapter serializes the selected historical plan and its original persisted generation snapshot. Historical priorities are not recalculated using current scheduling inputs.

Legacy revisions without generation snapshots retain their archived blocks, return unavailable explanation status and contain no fabricated priority or allocation evidence.

Missing or inaccessible historical revisions return HTTP 404. Invalid or unsupported generation evidence encountered during serialization returns a generic HTTP 500 response rather than exposing internal snapshot details.

The response does not expose the raw internal generation snapshot or internal recovery metadata. Retrieval does not modify saved plans, historical revisions or academic progress.

`StudyPlanHistory.jsx` displays the original planning evidence through its module-local `HistoricalPlanningEvidence` function. Displayed task titles may reflect current academic records.

Corrective implementation: `772b42ea990cf97880f3c0d6969bbcdf5b9c0394`.

See [TIM-311 corrective validation](../testing/TIM-311-historical-explanation-retrieval.md).

**Session reporting:** A confirmed report records outcome, completed minutes and reported-at time against historical revision/block evidence. Exact retries are idempotent; conflicting reports return 409. Missing/inaccessible evidence returns 404 and invalid values return 422. Retained sessions in accepted revisions resolve to their validated canonical historical report identity. Repeated block UUIDs are not globally equated.

**TIM-312 - Temporal reporting eligibility:** New reports submitted through `PUT /api/v1/planning/revisions/{revision_id}/blocks/{block_id}/report` are accepted only after the original archived study session has ended.

The timezone-normalized reporting timestamp must satisfy:

    session_end <= reported_at <= current_server_time

Temporal eligibility is enforced by `SqlAlchemyStudySessionReportRepository` before insertion, using the original historical block interval and trusted UTC server time.

| Temporal validation failure | HTTP status | Response detail |
| --- | --- | --- |
| Historical session has not ended | 422 | Study session has not ended. |
| Reporting timestamp precedes session end | 422 | Report timestamp must not precede the study session end. |
| Reporting timestamp exceeds current server time | 422 | Report timestamp must not be in the future. |

Rejected reports do not create or modify confirmed study-session progress. Existing exact retries retain their idempotent behaviour, and conflicting reports remain prohibited. Existing historical reports are not retrospectively modified.

Corrective implementation: `c24a64d1ceeaba0ecab1ed2e98ab98c909c778c5`.

See [TIM-312 corrective validation](../testing/TIM-312-temporal-report-validation.md).

**Recovery request:** `RecoveryPreviewRequest` accepts required timezone-aware `evaluated_at`, strict positive integer `max_block_minutes` (default 60) and strict boolean `for_acceptance` (default false). Acceptance-capable requests use trusted server evaluation time and a scheduling floor six minutes later. Student identity and authoritative proposal identity remain server-controlled.

**Recovery response:** `RecoveryPreviewResponse` carries source revision/plan identity, revision number, evaluation timestamp, status, proposal eligibility, proposal identifier, review reasons, protected/proposed blocks, task balances, priority explanations, allocations, unallocated minutes and optional nullable `proposal_token`.

| Recovery status | Meaning |
| --- | --- |
| `ready` | A recovery proposal can be presented without unallocated recovery effort. |
| `partial` | A proposal is available, but some recovery effort remains unallocated. |
| `needs_review` | Historical or current evidence requires review before proposing an actionable schedule. |

`needs_review` does not expose an actionable proposed schedule. The endpoint emits a null proposal identifier for review-required results.

**HTTP and ownership:** The endpoint depends on authenticated student identity; missing/inaccessible revisions return HTTP 404, while request-schema validation failures return HTTP 422.

**Mutation boundary:** Session reporting is a deliberate persistent write. Recovery preview is a calculation only: no plan replacement, report creation, task update, proposal persistence or acceptance occurs. Saving progress invalidates the prior client-side preview.

**Authenticated proposal reference:**

- `proposal_token` is a nullable, server-generated string with a
  maximum length of 4096 characters.
- The reference uses the versioned HMAC-SHA256 token codec and
  binds student, plan, source revision, proposal identity,
  evaluation settings, status and both canonical fingerprints.
- The provisional validity period is 300 seconds.
- Token issuance uses trusted server UTC time sampled within
  the shared student-lock transaction.
- With signing configuration absent, ordinary previews remain
  available and return a null token.
- Review-required results never receive a token. Future evaluation
  timestamps and proposed blocks that have reached their start
  time also prevent token issuance.
- `can_propose_blocks` describes calculation eligibility, not
  permission to accept or persist the proposal.
- Successful preview responses use `Cache-Control: no-store`.
- Malformed explicit signing configuration returns HTTP 503.
  Detected inconsistent issuance bindings return HTTP 500 with
  a generic error rather than exposing signing details.
- The token is authenticated, not encrypted. It must not be
  displayed to students or copied into diagnostic logs.
- Acceptance-capable tokens bind the scheduling floor and
  use a five-minute confirmation window with an additional
  one-minute scheduling margin.
- Ordinary unsigned previews remain available when signing is
  unconfigured, but acceptance requires valid signing configuration.
- Clients cannot supply authoritative replacement schedules.

### 3.3.2 FA2 - Explicit recovery acceptance

**Endpoint:** `POST /api/v1/planning/revisions/{revision_id}/recovery/accept`

| Model | Contract |
| --- | --- |
| `RecoveryAcceptanceRequest` | Strict nonempty `proposal_token` string, at most 4096 characters; strict boolean `confirmed`, required to be true |
| `RecoveryAcceptanceResponse` | `source_revision_id`, accepted `revision_id`, `revision_number`, nested `plan: PersistedStudyPlanResponse` |

Illustrative request:

    {
      "proposal_token": "<server-issued reference>",
      "confirmed": true
    }

Extra authoritative fields such as replacement blocks, student
identity, priority scores and remaining effort are not accepted.

| HTTP status | Meaning |
| --- | --- |
| 200 | Successful acceptance or exact successful retry |
| 401 | Missing or invalid authentication |
| 404 | Missing or inaccessible source evidence |
| 409 | Ineligible, stale, expired or conflicting proposal |
| 422 | Invalid request or confirmation not true |
| 503 | Missing or malformed signing configuration |

Unexpected runtime or persistence failures must not be treated as
successful acceptance.

**TIM-313 - Recovery acceptance validation protection:**

The recovery acceptance endpoint uses a dedicated `acceptance_router`
configured with `RecoveryAcceptanceRoute`, a subclass of FastAPI
`APIRoute` implemented in `recovery_preview.py`.

RequestValidationError failures are converted into sanitized HTTP 422
responses containing predefined validation messages.

These protected validation responses include:

    Cache-Control: no-store

The validation response does not serialize submitted proposal tokens,
raw request values, untrusted validation field names, raw validation
locations or exception context.

Malformed acceptance requests do not execute the acceptance operation
or invoke the persistence coordinator. They do not apply recovery
changes.

This correction is restricted to the recovery acceptance route.
It does not modify application-wide validation handlers, proposal
signing, ownership checks, stale-proposal handling or successful
acceptance semantics.

A well-formed request with confirmation set to false remains subject
to the existing explicit-confirmation rejection contract.

Request-validation failures remain distinct from HTTP 409 responses
for stale, expired, conflicting or otherwise ineligible proposals.

Corrective implementation: `ee306dcd11582f20f4c37c44d18bc0427c4606bd`.

See [TIM-313 corrective validation](../testing/TIM-313-recovery-validation-redaction.md).

Broader internal error classification and any application-wide
validation hardening remain separate concerns.

The acceptance coordinator acquires the shared student transaction
lock, checks ownership and receipts, verifies the proposal reference,
reconstructs authoritative evidence and rechecks temporal freshness.

It composes the complete accepted plan, applies required remaining
effort updates and persists the current plan, historical revision,
receipt and lineage atomically.

Protected sessions retain their original identity and interval.
A partial result retains explicit unscheduled effort.

Exact successful retries return the same accepted revision, including
after expiration. An unaccepted expired proposal cannot be accepted.

The React interface requires explicit confirmation and supports
cancellation, stale-proposal rejection and exact retries following
uncertain responses. Successful acceptance refreshes authoritative
task and saved-plan data.

**Implementation evidence:** `recovery_preview.py`,
`recovery_preview_schemas.py`, recovery application modules,
`backend/app/infrastructure/recovery_acceptance.py`,
`student_transaction_lock.py`, study-plan and session-report
repositories, `StudyPlanRecoveryPreview.jsx` and `TaskPriority.jsx`.

**Validation:** Real PostgreSQL complete/partial acceptance,
duplicate concurrent requests, rollback, exact retry, historical
aliases and repeated recovery passed. The live browser workflow
also passed. See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md).
### 3.4 FA4 — Learning-resource recommendations and feedback

**Source:** `backend/app/api/v1/resource_schemas.py`, `resources.py`, `backend/app/application/resources/`, `frontend/src/services/resourceApi.js`.

| Model | Fields and validation |
| --- | --- |
| `RecommendationRequestBody` | Required `topic`, trimmed 2–200 characters; optional `course_id`, `task_id` UUIDs; optional `difficulty` 1–5; optional `preferred_format` resource-format enum; optional `notes` up to 500 characters |
| `RecommendationResultResponse` | `topic`, `fallback_used`, `recommendations[]` |
| `RecommendationResponse` | `resource`, numeric `score`, `reasons[]`, `is_fallback` |
| `ResourceResponse` | Resource `id`, `title`, `url`, `provider`, `format`, `topics[]`, `description`, `difficulty` |
| `FeedbackRequestBody` | Required `resource_id: UUID`, `helpful: bool`, `topic` (2–200 chars); optional `comment` up to 500 characters |
| `FeedbackResponse` | Feedback `id`, `resource_id`, `helpful`, `topic`, optional `comment`, `recorded_at` |

**Example request** (illustrative):

```http
POST /api/v1/resources/recommendations
Authorization: Bearer <configured-token>
Content-Type: application/json

{
  "topic": "SQL joins",
  "difficulty": 2,
  "preferred_format": "video"
}
```

**Source-verified behaviour:** The recommendation API uses
the configured resource ranking manager. Hybrid ranking blends
semantic embeddings with keyword matching; keyword-only ranking
can be configured, and unavailable embedding-model loading can
fall back to keyword ranking.

The API checks student-owned optional course/task context,
exposes explanatory reasons, distinguishes fallback
recommendations and persists per-student feedback.

`ResourceRequest.jsx` consumes the real recommendation and
feedback APIs and shared saved-course/task selectors.

The ranking strategy is internal to the existing recommendation
contract. No separate semantic-ranking endpoint is required.
Feedback-driven model training is not established by the current
ranking implementation.

**Verification distinction:** `backend/tests/infrastructure/test_resources_http.py` uses a real repository stack with a seeded in-memory SQLite database. That supports a useful HTTP test pathway, but is **not** evidence that the same test exercised a live PostgreSQL server or AWS deployment.

---

### 3.5 FA3 - Analytics and reminder preferences

**Source:** `backend/app/api/v1/analytics.py`,
`reminder_preferences.py` and
`frontend/src/services/analyticsApi.js`.

The eight FA3 operations are listed in Section 2.

The analytics endpoints are student-scoped and derive metrics
from existing persisted task and study-block records.

Study-time consumption uses estimated effort minus remaining
effort, bounded below by zero.

The activity heatmap treats elapsed scheduled blocks as actual
activity. Study streaks are based on scheduled study dates.
Neither calculation directly measures confirmed completed
session effort.

The reminder preference payload contains lead_time_minutes
(0 to 1440), in_app_enabled, email_summary_enabled and
push_enabled.

When no saved preference exists, the GET endpoint returns a
15-minute lead time, enabled in-app reminders and disabled
email and push preferences.

The PUT endpoint persists the student's preference settings.
Preference persistence does not itself deliver email or push
notifications.

### 3.6 FA4 - Personalized effort estimation

**Source:** `backend/app/api/v1/effort_estimates.py`,
`effort_estimate_schemas.py`, `backend/app/application/estimation/`
and `backend/app/infrastructure/repositories/effort_history_reader.py`.

The read-only task effort-estimation response contains:

- task_id
- student_estimate_minutes
- suggested_minutes
- has_enough_history
- source
- history_size
- reason

The endpoint uses authenticated student identity and does not
automatically modify a task estimate. Missing or inaccessible
task evidence returns HTTP 404.

Current study-session completion evidence is bounded by planned
session duration. It is not unrestricted elapsed-effort
measurement.

The reviewed frontend has no identified consumer of this
endpoint's suggestion response.

See [FA4 effort-estimator contract](FA4_EFFORT_ESTIMATOR_CONTRACT.md).

### 3.7 Shared - Account status and registration

**Source:** `backend/app/api/v1/account.py`.

GET /api/v1/account checks whether the caller resolves to a
registered internal student identity.

POST /api/v1/account explicitly registers an eligible OIDC
identity when self-registration is enabled.

A newly created account returns HTTP 201. Existing eligible
accounts return HTTP 200. The response model is AccountStatus,
containing registered and created fields.

In local-demo mode, POST confirms the configured demo identity;
it does not create an OIDC account.

Ordinary protected academic APIs do not implicitly register
unknown external identities.

See [Student self-registration](S24.9-student-self-registration.md).

---

## 4. Shared authentication, authorization and error contracts

**Implementation:** `backend/app/api/v1/auth.py`, `backend/app/security/oidc_tokens.py`, `backend/app/security/oidc_runtime.py`, `backend/app/infrastructure/repositories/external_identity_repository.py`, `backend/app/api/v1/persistent_planning.py`.

All persistent course, scheduling-input, plan and resource endpoints depend on `get_current_student_id()`:

- **Local development:** `TIMEWISE_ENVIRONMENT=development` and `TIMEWISE_AUTH_MODE=local-demo` require a configured development bearer token and development student UUID. The Vite proxy can attach the token; it must **not** be committed into React source.
- **Staging/production OIDC mode:** Under `TIMEWISE_AUTH_MODE=oidc`, the backend verifies access tokens and resolves them through the external-identity mapping. Auth0 browser login and explicit account registration are implemented when correctly configured. Ordinary protected endpoints require an existing internal student identity. These capabilities do not establish public production deployment.
- **Student isolation:** Controller/service/repository operations use authenticated student identity and ownership filters; opaque UUIDs alone are not authorization. Some foreign/inaccessible IDs deliberately return 404 instead of revealing whether another student's record exists.
- **Database lifecycle:** An application-scoped `DatabaseEngineManager` supplies request-scoped SQLAlchemy sessions; the pool is disposed on application shutdown. Persistent plan generation commits its transaction before replying.

### Error categories (not a promise that every endpoint emits every code)

| HTTP code | Applicable scenarios supported in inspected code | Representative source |
| --- | --- | --- |
| `401 Unauthorized` | Missing/invalid bearer token | `auth.py` |
| `403 Forbidden` | Valid OIDC identity with no provisioned internal student mapping | `auth.py` |
| `404 Not Found` | Missing/inaccessible course, task-related records, saved plan, selected recommendation context or resource | `courses.py`, `scheduling_inputs.py`, `persistent_planning.py`, `resources.py` |
| `422 Unprocessable Entity` | Pydantic validation failures: invalid UUID, missing/extra fields, invalid time interval, out-of-range effort/weight/difficulty/topic; selected resource domain validations | `*_schemas.py`, `resources.py` |
| `503 Service Unavailable` | Missing authentication/identity configuration, unavailable identity storage, or unconfigured database engine | `auth.py`, `persistent_planning.py` |

**Caution:** Other database/runtime errors are not exhaustively specified in this table. Confirm endpoint-specific negative cases with the current OpenAPI specification and mapped tests rather than asserting universal error coverage. API bodies should not expose secrets, credentials or another student's data.

### OpenAPI and runtime verification

When running the intended local backend configuration:

- Swagger UI: `http://localhost:8000/docs`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

Compare the actual OpenAPI paths, schemas and response codes
with this document. Framework documentation routes are not
included in the 40 source-identified application operations.

The expected source-derived inventory is 40 operations, or
41 when the conditional local-demo planning route is mounted.

Earlier M9.6.9 OpenAPI verification remains historical.
Fresh runtime inventory verification and formal review against
the final integrated baseline remain outstanding.

---

## 5. Cross-functional integration matrix — TIM-226

This section distinguishes *source-connected* pathways from partially completed or merely planned handoffs.

| Producer → consumer | Data / interface | Source evidence | Source-visible state and historical validation evidence | Owner review |
| --- | --- | --- | --- | --- |
| FA1 course management → FA2 scheduling | Saved course UUID and course details; `GET /api/v1/courses` / `PUT .../{course_id}` | `courses.py`, `scheduling_inputs.py`, `planningApi.js`, `AcademicIntake.jsx`, `TaskPriority.jsx` | **Connected:** courses persist and FA2 tasks reference courses | Marcel + Nawaf: pending API-contract review |
| FA1 confirmed assessments → FA2 tasks | `POST /api/v1/courses/{course_id}/assessments/{assessment_id}/confirm` → persisted task with `source_assessment_id`, deterministic `planning_task_id` | `assessments.py`, `assessment_service.py`, `task_factory.py`, `scheduling_inputs_writer.py`, `AcademicIntake.jsx` | **Connected in source**; edit-persistence regression and browser refresh verified; formal handoff acceptance pending | Marcel + Nawaf: pending |
| FA2 persisted inputs → FA2 planner | Student-owned tasks, free windows, commitments via `GET /api/v1/scheduling-inputs/*` | `scheduling_inputs.py`, `persistent_planning.py`, `planning_workflow.py` | **Implemented:** persistent planning reads stored inputs | Nawaf: pending final API acceptance |
| FA2 persistent plan → FA3 analytics | `GET /api/v1/planning/plans/latest`, course/task lists; blocks, priorities, allocations | `frontend/src/pages/Dashboard.jsx`, `MainDashboard.jsx`, `planningApi.js`; `frontend/e2e/fa3-dashboard.spec.js` | **Connected in source:** dashboard fetches persisted data and uses registered FA3 analytics; calculated activity is not necessarily confirmed progress | Rowan + Nawaf: pending contract acceptance and final live validation |
| FA1/FA2 saved context → FA4 recommendations | `GET /api/v1/courses`, `GET /api/v1/scheduling-inputs/tasks`; optional course/task UUIDs in `POST /resources/recommendations` | `ResourceRequest.jsx`, `resourceApi.js`, `resources.py`, `study_context_reader.py` | **Connected in source:** saved course/task selection, student-scoped context and configured hybrid or keyword-ranked resource responses | Zain + Marcel/Nawaf: pending contract review |
| FA4 feedback → FA4 UI | `POST /api/v1/resources/feedback`, `GET /api/v1/resources/feedback` | `ResourceRequest.jsx`, `resourceApi.js`, `resources.py` | **Connected in source:** saved feedback and reload path | Zain: pending final acceptance |
| FA4 feedback/recommendations → FA3 analytics | Proposed engagement indicators | No dedicated cross-FA analytics endpoint established by inspected router inventory | **Planned / not established** | Rowan + Zain: pending |
| FA2 missed sessions / partial sessions -> F-05 adaptive recovery | Historical revisions, confirmed reports, current inputs, signed preview and explicit acceptance | Recovery orchestration, recovery API, `recovery_acceptance.py`, persistence repositories and `StudyPlanRecoveryPreview.jsx` | **Implemented and live-integrated:** student-confirmed recovery, atomic effort/plan persistence, protected sessions and repeated recovery verified; manual override remains separate | Nawaf: technical validation complete; formal acceptance pending |
| FA1 PDF/document extraction → academic intake | Proposed document processing/upload and extraction | `SyllabusImport.jsx` → `POST /syllabus/extract` → review → course matched or created via `PUT /courses/{id}` → drafts via `PUT .../assessments/{id}` | **Implemented for text-based PDFs; OCR planned** | Marcel; TIM-23/24 |

The additional effort-history integration is:

| Producer / consumer | Contract | Source-visible state |
| --- | --- | --- |
| FA2 session history / FA4 effort estimator | Student-scoped historical reports, revision blocks and task context | Read-only backend integration implemented; elapsed-effort measurement remains bounded |
| FA4 effort estimator / FA2 student interface | Suggested task effort | Backend response available; frontend consumption not established |

The current [Model-to-Code Traceability](model-traceability.md)
section supersedes older implementation-status descriptions.
Historical checkpoints remain available for provenance.

### Cross-functional design decisions and pending confirmations

1. **Shared contracts, not duplicate services:** FA3 consumes shared FA1/FA2 data and its registered analytics APIs; FA4 uses saved course/task identifiers and existing effort-history evidence instead of duplicating academic storage.
2. **Student identity is server-derived:** FA-owned endpoints must preserve `get_current_student_id()` and student ownership restrictions.
3. **Planned is not implemented:** AWS hosting, FA1 OCR for scanned documents, FA2 initial acceptance and manual block overrides, autonomous recovery, external notification delivery and broader cross-FA engagement analytics remain separate concerns. Configured Auth0 registration and hybrid semantic ranking are implemented.
4. **No additional endpoint is required solely to satisfy TIM-225/TIM-226:** This document describes existing contracts and decisions. Any future endpoint must be added to the inventory only after source and tests establish it.
5. **Team review required:** Diagram approval does not automatically constitute approval of HTTP schemas, error semantics, data ownership or cross-FA contract compatibility.

---

## 6. Implementation and test traceability

The following are **test and source paths found in the snapshot**, not fresh test execution results.

| Subject | Source / tests to link during acceptance | Evidence needed before claiming tested |
| --- | --- | --- |
| FA1 course HTTP and isolation | `backend/tests/test_courses_api.py`; `backend/tests/infrastructure/test_courses_http.py`; `backend/app/api/v1/courses.py` | Targeted test results at reviewed commit; course ownership/negative cases |
| FA1 assessment CRUD and FA2 handoff | `backend/tests/test_assessments_api.py`; `backend/tests/application/test_assessment_service.py`; `backend/tests/infrastructure/test_assessment_repository.py`; `assessments.py`, `task_factory.py` | Check updated assessment with a new GET, then confirm; verify task title/weight/deadline/effort and duplicate prevention, ownership, and 409 responses; record test results at the stabilization-branch commit |
| FA2 scoring and explanation | `backend/tests/domain/test_priority_engine.py`, `test_priority.py`, `test_task_ranking.py`; `backend/tests/application/test_prioritize_tasks.py` | Named scenarios, expected priority/contribution results and reviewed Git revision (TIM-204) |
| FA2 availability and allocation | `backend/tests/domain/test_capacity.py`, `test_study_allocator.py`; `backend/tests/application/test_planning_workflow.py` | Constraint and nonoverlap test mapping |
| FA2 request/response contracts | `backend/tests/test_persistent_planning_api.py`, `test_planning_schemas.py`, `test_planning_adapter.py` | Valid/invalid payload, ownership and HTTP error mapping (TIM-205) |
| FA2 persistence and recovery | `backend/tests/infrastructure/test_persistent_planning_http.py`, `test_scheduling_inputs_http.py`, `test_saved_plan_recovery.py`; `backend/tests/test_persistent_planning_recovery.py` | Separate SQLite/mock or PostgreSQL environments accurately; only claim live PG when actually run |
| FA2 React integration | `frontend/e2e/persistence-m8.spec.js`, `persistent-plan-generation.spec.js`, `planning-inputs.spec.js`, `saved-plan-recovery.spec.js`, `planning-workflow.live.spec.js` | Note mocked versus live browser runs and associate run output with commit (TIM-206) |
| FA3 dashboard consumption | `frontend/e2e/fa3-dashboard.spec.js`, `fa3-home.spec.js`, `fa3-responsive.spec.js`; `frontend/src/pages/Dashboard.jsx` | Actual backend consumption is source-visible; Playwright specimens may mock API |
| FA4 ranking, feedback and isolation | `backend/tests/application/test_recommend_resources.py`, `backend/tests/infrastructure/test_resources_http.py`; `backend/app/api/v1/resources.py`; `frontend/src/pages/ResourceRequest.jsx` | Real HTTP test here uses seeded in-memory SQLite; obtain reviewed pass results and any separate live database evidence |
| Shared authentication | `backend/tests/test_auth.py`, `test_oidc_tokens.py`, `test_production_student_auth.py`, `test_demo_route_security.py` | Check local-demo vs OIDC semantics, unprovisioned identity and demo-route suppression |
| Database lifecycle and concurrency | `backend/tests/infrastructure/test_database_engine_lifecycle.py`, `test_concurrent_plan_generation_pg.py` | PostgreSQL-specific tests require explicit opt-in and safe test setup |

**Previously recorded evidence (not re-executed for this document):** The November 14 Jira FA2 comments refer to `develop` revision `cfbeacc74bb447489fc376627e6a317ade922aa2`, with **354 backend tests passed / 14 skipped**, a passing frontend build and **17 mocked Playwright tests passed**; the earlier November 9 local PostgreSQL browser generation/refresh recovery demonstration is separate. **Do not relabel these results as a new test run at `0769ac6` or the subsequent FA1 stabilization branch**.

### Suggested verification sequence (reviewer-operated)

1. Check out the intended stabilization branch revision; confirm only the expected source/test/document changes are present before making a clean commit.
2. Inspect the registered routes through `backend/app/main.py` and `http://localhost:8000/openapi.json`.
3. Run selected backend/unit/integration tests and the frontend build; record **exact command, commit, environment, counts and skips**.
4. Review FA3/FA4 current UI API consumption and the related test output; distinguish mocked API tests from real FastAPI/PostgreSQL traffic.
5. Use an approved isolated PostgreSQL test environment for any database tests. **Do not enable PostgreSQL integration tests against valuable development data without reviewed rollback/cleanup safeguards.**
6. Obtain each functional-area owner's recorded review (including mismatches or open limitations).
7. Commit this document on the stabilization branch and merge into `develop` through the team's normal review/PR process, then link the merged commit and approved review evidence in Jira.

Example Windows PowerShell commands for *non-live-PostgreSQL* regression inspection (only when dependencies are installed):

```powershell
Push-Location backend
$env:TIMEWISE_PG_TESTS = "0"
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location

npm --prefix frontend run build
```

These commands are **instructions**, not claimed execution results.

---

## 7. Review and acceptance checklist

### TIM-225 — Shared API request, response and authorization contracts

- [x] Source-based inventory and ownership distinction documented; December 7 inventory contains 40 registered application operations plus conditional demo.
- [x] Request/response schemas and validation boundaries described.
- [x] Student identity, ownership and HTTP error categories documented.
- [x] Source paths and test-path references identified.
- [x] Verify feature-branch route inventory and key recovery acceptance schemas against generated OpenAPI.
- [ ] Confirm complete contract details against the final merged `develop` baseline.
- [ ] Obtain cross-FA contract review / resolve recorded discrepancies.
- [ ] Commit Markdown file and add reviewed commit/PR evidence to Jira.

**Closure condition:** Team-reviewed contract catalogue matches the shared baseline and its exceptions are documented.

### TIM-226 — FA1–FA4 integration and model traceability

- [x] Producer, consumer, data, code evidence and implementation status identified.
- [x] Current versus planned integration gaps clearly separated.
- [x] VPository model subjects and existing test paths cited.
- [ ] Marcel confirms FA1 course/assessment source and handoff boundary.
- [ ] Rowan confirms FA3 dashboard's saved-plan consumption and remaining limitations.
- [ ] Zain confirms FA4 recommendation/feedback contract and live-integration evidence.
- [ ] Nawaf confirms FA2 planner ownership/error contracts and final source-to-model correspondence.
- [ ] Record review results and link VPository / Git evidence on Jira.

**Closure condition:** Each functional owner validates the relevant contract status; incomplete integrations remain clearly identified.

### TIM-38 — Parent API and cross-subsystem contracts

- [ ] TIM-225 is Done.
- [ ] TIM-226 is Done.
- [ ] Link merged documentation revision, VPository, test evidence, open decisions and owner review.
- [ ] Final acceptance comment records what was reviewed, without claiming planned integrations as delivered.

**Closure condition:** Both child deliverables are accepted and the parent has an auditable evidence trail.

---

## 8. Release limitations and future evolution

At the reviewed snapshot, the application has source-visible live-data wiring for FA1 academic intake, FA2 planning and recovery, FA3 dashboard and analytics, FA4 recommendations and feedback, and shared account management. Nevertheless, the project remains an **integrated development PoC**, not a verified public production deployment. Outstanding items include:

- FA1 text-based PDF syllabus extraction is implemented (suggestions reviewed and saved as drafts); OCR for scanned documents remains deferred. Assessment CRUD and confirmation→FA2 task are now source-connected, but the edit fix is locally verified; formal FA-owner acceptance and full document intake remain pending. The `type` field from the earlier prototype is not included in this backend contract.
- FA2 F-05 explicit recovery acceptance, progress lineage, durable receipts and transactional freshness verification are implemented and locally validated. Manual study-block movement, autonomous adjustment policies and formal product acceptance remain outstanding.
- FA3 analytics are implemented, but elapsed scheduled activity and scheduled-date streaks must not be interpreted as confirmed study completion. External notification delivery remains outstanding.
- FA4 hybrid semantic ranking and keyword fallback are implemented. Feedback-driven learning, frontend effort-estimator consumption and the bounded effort-history measurement limitation remain separate concerns.
- Configured Auth0 sign-in and explicit account registration are implemented. Production operational readiness, cloud networking/secrets/backups, AWS deployment and independent-user acceptance remain separate verification matters.

The intended path is incremental: stabilize the source-verified API contracts, preserve user-scoped ownership guarantees, validate current integration flows, and add separately tested use cases only where future release scope permits.

---

## 9. Review record (complete before Jira closure)

| Reviewer / FA | Review date | Scope reviewed | Result / issues / reference |
| --- | --- | --- | --- |
| Marcel / FA1 | Pending | Course and assessment contracts; FA1→FA2 handoff | Pending |
| Nawaf / FA2 | Pending | Scheduling inputs; persistent plans; ownership/error contracts | Pending |
| Rowan / FA3 | Pending | Saved-plan/dashboard consumption, data provenance and missing metrics | Pending |
| Zain / FA4 | Pending | Resource/feedback contracts and optional course/task context | Pending |

**Final review decision:** Pending.
**Approved source revision:** Pending FA-owner review. M9.6.8 and S25 validation remain historical evidence. Subsequent FA2 corrective validation is documented in the three corrective records; final integration verification remains pending.
**Documentation commit / PR:** Pending.
**Open discrepancies:** The S25 zero-block saved plan remains a historical observation. M9.6.8A separately demonstrated a nonzero 150-minute accepted recovery plan in isolated PostgreSQL. Complete live cross-FA validation, current develop integration, FA-owner approval and independent-user testing remain pending.

---

## 10. Reference links

- [Shared TimeWise Visual Paradigm VPository](https://online.visual-paradigm.com/w/qpelfemc/vpp-publish/TimeWise-Capstone/timewise-capstone/)
- [TIM-225 — Shared API contracts](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-225)
- [TIM-226 — Cross-functional integration traceability](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-226)
- [TIM-38 — Parent API and integration contracts](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-38)
- `docs/architecture/model-traceability.md` — current Elaboration correspondence and preserved historical traceability
- `docs/architecture/ADR-001-layered-modular-monolith.md` — architectural rationale
- `docs/setup/LOCAL_DEVELOPMENT.md` — local startup/configuration guidance
- FastAPI runtime OpenAPI: `http://localhost:8000/openapi.json` (available only with a running local backend)

**Maintenance note:** If the application adds/removes routes, changes schemas, or transitions a planned integration to implemented, update both this matrix and its associated model/test traceability in the same reviewed change.

## M9.6 final acceptance test references

- `backend/tests/infrastructure/test_recovery_acceptance.py`
- `backend/tests/infrastructure/test_fa2_recovery_preview_pg.py`
- `backend/tests/infrastructure/test_student_transaction_lock_pg.py`
- `frontend/src/services/planningApi.recovery.test.mjs`
- `frontend/e2e/study-plan-recovery-preview.spec.js`

See [FA2 completion record](FA2_M9_COMPLETION_2026-11-25.md)
for final validation counts, executed scenarios and limitations.
