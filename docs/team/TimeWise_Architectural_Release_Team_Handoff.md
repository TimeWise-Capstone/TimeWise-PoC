# TimeWise — Architectural Release Team Handoff and Implementation Checklist

> **Later S25 update, November 17:** The historical FA1/FA3/FA4 pending-work descriptions below predate the newer `0769ac63` source and stabilization tests. FA1 assessment CRUD/confirmation-to-FA2 handoff is implemented; FA1 edit persistence passed local regression/refresh checks; FA3 browser mock coverage passed; FA4 migration and feedback retrieval succeeded locally. Backend: **417 passed, 14 skipped**; Playwright: **43 passed**; build passed. The last saved plan returned **0 blocks**. See [S25 validation record](../architecture/S25_VALIDATION_2026-11-17.md) for limitations. This note does **not** approve tasks, change assignments, or replace individual owner sign-off.

**Project:** INFO 49635 — TimeWise Capstone / `TimeWise-PoC`
**For:** Marcel (FA1), Nawaf (FA2), Rowan (FA3), Zain (FA4)
**Prepared:** November 9, 2026; **updated shared-infrastructure checkpoint:** November 12, 2026 (S24/PR #13)
**Purpose:** Assign clear, non-overlapping implementation, integration, modeling, testing, and reporting responsibilities for the Architectural Release.

> **Read this first.** This is an actionable *team coordination proposal* based on the latest shared source dump and verified development logs—not a replacement for the professor's rubric, approved scope, Jira assignments, or the authoritative Visual Paradigm model. Owners should confirm priorities, issue assignments, and the submission date at the next team check-in. **Do not mark work “Done” based only on this document.**

## Current source checkpoint — November 17, 2026 (`develop` at `de5af28`)

The documentation below was originally a **November 9–12 development handoff**, and its unchecked FA3/FA4 tasks describe a *historical baseline*, not the final November 17 repository. Refer to the dated [Architectural Release source status](../architecture/ARCHITECTURAL_RELEASE_STATUS_2026-11-17.md), [model traceability](../architecture/model-traceability.md) and [test plan](../testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md) for current implementation and evidence.

| Champion | Current integrated-source outcome | Still to verify/finish |
| --- | --- | --- |
| Marcel (FA1) | Student-owned course persistence and assessment domain/service/repository foundations | Assessment HTTP/React persistence/confirmation and confirmed-assessment handoff; PDF extraction is future work |
| Nawaf (FA2) | Deterministic scheduling, explainable scores, saved planning input and recovery paths, PostgreSQL concurrency locking | Live cross-FA changed-input regeneration, missed-session recovery and manual scheduling controls |
| Rowan (FA3) | API-backed dashboard/home page, priority and study-block summaries, seven-day scheduled-workload heatmap; 19 mocked Playwright scenarios authored | Execute Playwright/build, perform live saved-plan browser verification, and retain future labels for completion history/reminders |
| Zain (FA4) | Resource-recommendation and feedback endpoints, keyword ranking/fallback, curated SQLAlchemy catalogue, React API integration | Verify PostgreSQL migration and end-to-end resource request/feedback recovery; embeddings and feedback-based reranking remain planned |

The November 17 source-only review reported **395 backend tests passed, 14 skipped** in an isolated run; it is not full browser, PostgreSQL or production acceptance. The current code does **not** establish a finished FA1 assessment-to-FA2-to-FA3/FA4 user workflow. This document must not be used to mark Jira work accepted automatically.

The working `develop` documentation update is a deadline-specific integration correction; it does **not** revise the team's long-term PR-review policy or create a new release approval.

## Historical delivery checkpoint — November 12, 2026 (post-S24 merge)

**Latest shared source status:** `develop` synchronized at `7d92579`
(PR #13). S22 app-scoped SQLAlchemy engine/session lifecycle (PR #11),
S23 same-student PostgreSQL plan-generation locking (PR #12), and S24
backend provider-neutral JWT verification, external-identity mapping,
authentication-dependency integration and demo-route hardening (PR #13)
are merged. S24 regression: **354 passed, 14 skipped**; focused security:
**66 passed**; isolated PostgreSQL identity integration: **one passed**.
The S24 migration `61bb8a94db37` was applied to `timewise_s23_test`,
**not** to the protected `timewise_dev`. Live IdP setup, browser PKCE
login, secure account provisioning and public deployment are still pending.

The November 9 M8 checkpoint retained immediately below is historical
evidence, not the current Git baseline.

**Historical M8 shared baseline:** PR **#9** (`feature/m8-react-persistent-integration`) was merged into `develop`; local/remote `develop` were synchronized at merge commit **`7a45b86`**. The shared implementation is the **single TimeWise-PoC repository**, not a separate copy of any FA. The historical M8 image is retained at `docs/TimeWise System Architecture Diagram V1.png` and is an *illustrative system overview*, not a replacement for the authoritative Visual Paradigm software architecture or deployment diagrams.

**Verified FA2 integration evidence:** Backend checkpoint `ec4ae8c` added persisted result/explanation snapshots; frontend checkpoint `6e31677` connected React generation/recovery and unsaved-input protection; documentation checkpoint `aab715d` added the diagram. Local backend regression: **292 passed, 12 skipped** (PostgreSQL-specific tests disabled for that run). Frontend Playwright: **22 passed, 2 skipped** (two legacy `@live` tests). S21.12S completed a **rollback-only HTTP verification against the approved existing local PostgreSQL database**, preserving its prior records; this was not a separate disposable test database. On November 9, the real React app successfully generated and persisted a 120-minute, two-block plan for a development student and recovered it after browser refresh (F5). Do not present this single local run as a production deployment or exhaustive multi-user browser acceptance test.

**What teammates should do now:** From the current `develop` branch, implement their own FA slices through reviewed PRs. Marcel: assessment CRUD/confirmation and honest manual/PDF intake. Rowan: saved-plan-backed dashboard and analytics. Zain: real resource recommendations, fallback and persisted feedback (embeddings/Hugging Face as a separately tested enhancement). Nawaf: adaptive recovery workflows, FA2 model traceability, integration evidence. Confirm Jira issue ownership, report/deployment responsibilities and professor due date at the team check-in.

**Status reconciliation:** The implementation baseline below includes historical source evidence. The post-M8 outcomes in this section and the updated FA2 checklist supersede earlier S21.11C-only claims. All unverified FA1/FA3/FA4 details remain work to validate with their champions.

## 1. What we are building—and what we are not

**TimeWise-PoC is the single team PSPI (Potentially Shippable Product Increment).** It is a modular-monolith application consisting of a React/Vite frontend, a FastAPI backend, PostgreSQL persistence, and four logical Functional Areas (FAs). It is **not** four separate apps or four microservices.

Our minimum demonstrable student journey should be:

1. **FA1 (Marcel):** Student enters or imports a course and assessment, reviews the extracted/entered information, and confirms it.
2. **FA2 (Nawaf):** Confirmed/saved academic work, availability, and commitments become scheduling inputs; TimeWise generates explainable priorities and feasible study blocks, persists them, and reloads them.
3. **FA3 (Rowan):** Dashboard displays the **same saved** student workload, priorities, and study blocks, with useful analytics—not unrelated hardcoded values.
4. **FA4 (Zain):** Student requests help with a weak topic and receives relevant learning resources with reasons, a fallback, and recorded feedback.

**Boundary of the Architectural Release:** A coherent, working, testable local PoC is the priority. Production login, a complete cloud deployment, sophisticated ML, a live reminder delivery service, and autonomous AI PDF parsing must **not** be claimed as complete unless actually implemented and demonstrated. Maintain the existing **Digital Paper** styling; avoid redesigning the app.

### Ownership at a glance

| Functional Area | Champion | Own the functional outcome | Shared systems you may reuse; do not rebuild |
|---|---|---|---|
| FA1 — Academic Intake | **Marcel** | PDF/manual intake, course and assessment review, confirmation, persistence, FA1→FA2 handoff | Existing course models/routes, assessment domain/repository, shared auth and DB |
| FA2 — Scheduling & Adaptive Recovery | **Nawaf** | Task prioritization, capacity, allocation, saved plans/explanations, regeneration, persistent React planning page | Common shell, shared auth, course data supplied by FA1 |
| FA3 — Student Experience & Analytics | **Rowan** | Live student dashboard, workload visualization, progress indicators, useful empty/error states | Existing FA2 planning/read APIs and saved academic data |
| FA4 — Personalization & Recommendations | **Zain** | Resource request, grounded retrieval/ranking, explanations, fallback, feedback persistence | Student courses/tasks, existing UI, shared FastAPI/PostgreSQL patterns |

**Every champion** also owns the corresponding modeling package, test evidence, Jira updates, and a short report contribution for their FA. All four must participate in integration and demo verification.

## 2. Verified implementation baseline (avoid duplicate work)

**Historical source basis:** Original pre-M8 handoff reviewed `full_src_dump_2026-11-09_00-03-50.txt` (164 files; HEAD `a6b2a36`). A later 167-file dump (2026-11-09 00:59 local) includes the S21.12S implementation; the completed M8 commits, merge and test results are supported by reported local verification logs. Current merged baseline is `develop` at **`7d92579`** after PR #13.
The M8 status table below is retained as historical feature evidence;
S22–S24 shared infrastructure and authentication updates supersede its
older database/authentication status. Teammates should check Git history.

| Capability | Evidence/status as of handoff | Do not misrepresent |
|---|---|---|
| Shared React app, navigation and UI | Existing `frontend/src/` pages and layout | Some screens remain prototypes |
| Local FastAPI + PostgreSQL | Backend layers, SQLAlchemy, Alembic; S22 shared engine/session lifecycle and S23 PostgreSQL row locking merged | No autoscaling or public deployment verified |
| S24 shared backend authentication | Strict access-token validation, read-only `external_identities` mapping and `get_current_student_id()` integration (PR #13) | Local-demo remains development-only; real IdP login/provisioning not configured |
| S24 demo endpoint restriction | Unauthenticated demo route is registered only in explicit local-demo development | Do not use as a public API |
| Course persistence | `GET/PUT /api/v1/courses` and `AcademicIntake.jsx` course API integration | Assessment state in that page is still session-only |
| FA2 task, availability, commitment persistence | Authenticated scheduling-input endpoints and `TaskPriority.jsx` save/load | Unsaved edited fields must not be treated as saved input |
| FA2 deterministic scheduling | Priority factors, available capacity, confirmed commitments, feasible allocations | Not yet complete user-facing adaptive recovery |
| FA2 explanation snapshots | M8.3 schema, serializer, repository, service; S21.12S rollback-only PostgreSQL E2E passed | Historical explanations are stored on generation; legacy plans may not have snapshots |
| FA2 persistent API recovery and latest plan | PR #9 merged into `develop`; 292 backend tests passed, 12 skipped; S21.12S E2E passed | Local demo authentication remains non-production; verify live student isolation per environment |
| FA2 React persistent plan UI | Generate/recover, explanation display, refresh recovery and unsaved-input guards merged in PR #9 | Manual block adjustment, plan acceptance and autonomous missed-session recovery remain unimplemented |
| FA3 dashboard | `MainDashboard.jsx`, `Dashboard.jsx` exist | Dashboard analytics/display still use static/demo data |
| FA4 recommendations | `ResourceRequest.jsx` contains request/results/feedback screens | Recommendations, course/task options, and feedback are prototype/local, not backed by a service |
| FA1 PDF upload | PDF selection UI exists in `AcademicIntake.jsx` | File is selected **locally only**; no real upload/extraction |
| Deployment | Local Vite→FastAPI→Docker PostgreSQL topology | Public AWS deployment **not verified** |

**Backend recovery API (verified in M8 / PR #9):**

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/v1/courses` | Student-owned courses |
| `PUT` | `/api/v1/courses/{course_id}` | Save course |
| `GET` / `PUT` | `/api/v1/scheduling-inputs/tasks` / `/tasks/{task_id}` | Read/save academic tasks |
| `GET` / `PUT` | `/api/v1/scheduling-inputs/availability` / `/availability/{window_id}` | Read/save availability |
| `GET` / `PUT` | `/api/v1/scheduling-inputs/commitments` / `/commitments/{commitment_id}` | Read/save commitments |
| `PUT` | `/api/v1/planning/plans/{plan_id}` | Generate/regenerate from **stored** inputs |
| `GET` | `/api/v1/planning/plans/{plan_id}` | Recover a saved plan and explanations |
| `GET` | `/api/v1/planning/plans/latest` | Recover the most recently generated student-owned plan; 404 if none |
| `POST` | `/api/v1/demo/planning/generate` | Existing stateless **demo-only** scheduler; do not use for the final saved-plan workflow |

The persistent plan response includes `plan_id`, `blocks`, `total_scheduled_minutes`, and the newer `evaluated_at`, `priorities`, `allocations`, `explanation_available` fields. For legacy saved plans, explanations may be unavailable; use the flag instead of inventing them. Check FastAPI `/docs` for the current validated schemas before writing a client.

## 3. Marcel — FA1: Academic Intake

**Your deliverable:** A student can add a course, intake an assessment (manually and, if feasible at PoC scope, from a PDF), inspect/correct the values, confirm it, and make it available as a valid scheduling task. **Do not implement a new scheduler.**

### Current code to start with

- Frontend: `frontend/src/pages/AcademicIntake.jsx`, `AcademicIntake.css`.
- Courses: `backend/app/api/v1/courses.py`, `course_schemas.py`, `backend/app/domain/academic/course.py`.
- Assessments: `backend/app/domain/academic/assessment.py`, `backend/app/application/intake/assessment_service.py`, `backend/app/infrastructure/models/assessment.py`, `backend/app/infrastructure/repositories/assessment_repository.py`.
- FA1→FA2 bridge: `backend/app/application/planning/assessment_inputs.py`, `task_factory.py`.

### Required next steps — priority order

- [ ] **FA1-1: Finish a persistent assessment CRUD/confirmation slice.** Define and implement authenticated, course-owned assessment **create/list/update/confirm** endpoints and client methods. The existing `SqlAlchemyAssessmentRepository.save_for_student` only **updates an existing assessment**; implement a safe creation path, rather than assuming creation already works.
- [ ] **FA1-2: Replace the page's session-only assessments.** Load assessments by saved course, create/edit them through the backend, show loading/error/empty states, and verify they survive a browser refresh.
- [ ] **FA1-3: Make confirmation explicit.** Student reviews title, due date **with timezone**, grade weight, estimated effort, difficulty, and course association before confirming. Unconfirmed candidates must not silently become scheduler input.
- [ ] **FA1-4: Establish FA1→FA2 data contract with Nawaf.** On confirmation, ensure an `academic_task` can be created/linked using a stable UUID and `source_assessment_id`, or document the approved alternate mapping. Reuse `create_task_from_assessment()` where appropriate. Do not create duplicate tasks on every refresh or confirmation retry.
- [ ] **FA1-5: Implement a truthful PDF intake PoC.** The current UI only chooses a PDF. Add an upload/preview/extraction path that produces **editable draft candidates**, not automatically confirmed records. Scope to realistic syllabus samples; flag fields the parser cannot reliably extract. Manual entry must remain a supported fallback.
- [ ] **FA1-6: Add tests.** Owned-course checks, create/edit/confirm, validation, refresh persistence, invalid PDF/empty document, and assessment-to-task linkage. No cross-student reads/writes.

**FA1 acceptance demonstration:** Select a syllabus PDF or manually enter an assessment → correct its fields → confirm → refresh → assessment still exists → resulting schedulable task is visible to FA2. Show one unconfirmed candidate being excluded. If PDF extraction is not reliable by the cut-off, explicitly demo the manual/confirmation path and mark PDF parsing incomplete.

**FA1 integration contract:** `course_id` must refer to a course owned by the current student. A schedulable task with `source_assessment_id` requires the referenced assessment to be confirmed and on the same course. The task contract includes `id`, `course_id`, `title`, `due_at`, `weight_percent`, `estimated_effort_minutes`, `remaining_effort_minutes`, `difficulty`, and optional `source_assessment_id`. Align with existing backend Pydantic models; do not invent an incompatible DTO.

**FA1 modeling/report evidence:** FA1 Structural Overview, intake/confirm collaboration and interaction sequence(s), mapping from model operations to real routes/services, tests and screenshots, and explicit treatment of draft vs confirmed data.

**Avoid editing without coordination:** FA2 scoring/allocation code, `TaskPriority.jsx`, or the shared authentication middleware.

## 4. Nawaf — FA2: Scheduling and Adaptive Recovery

**Your deliverable:** End-to-end generation, persistence, retrieval, and regeneration of explainable study plans from *saved* student data. This remains the scheduling engine that FA1, FA3, and FA4 consume.

### Already implemented

- Priority model with deadline, grade weight, effort, difficulty, and capacity contributions.
- Confirmed-commitment subtraction, deterministic non-overlapping study blocks, shortfall reporting.
- Academic task/availability/commitment persistence and React save/load.
- M8.3 snapshot schema, application serializer, repository saving, recovery and latest-plan HTTP routes; S21.12S real PostgreSQL rollback-only verification passed.
- M8 React saved-plan generation, latest-plan recovery, F5 refresh recovery, and unsaved-input safeguards merged through PR #9.

### Remaining required steps — priority order

- [x] **FA2-1: S21.12S — Real PostgreSQL E2E verification.** Completed an approved, rollback-only HTTP workflow within the *existing local development PostgreSQL database*; validated persistent generation/retrieval/latest, regeneration, student isolation and fresh-connection record-count preservation. No temporary records remained. Avoid describing this as a separate isolated database.
- [x] **FA2-2: M8 React persistent plan integration.** React now uses persistent `PUT /api/v1/planning/plans/{plan_id}` and latest-plan recovery rather than the demo POST for its study-plan generation flow. Implemented in PR #9 while retaining the Digital Paper UI.
- [x] **FA2-3: Prevent unsaved-input mismatch.** Browser regressions verify dirty task/window/commitment forms and failed saves block generation; the persistent scheduler uses stored input. Continue to test additional edit/error edge cases in M9.
- [x] **FA2-4: Show stored explanations.** React recovers the saved priority contributions, allocations, blocks and explanation-availability state, including 404/error handling. Historical reasons are not recomputed when a saved plan is loaded.
- [ ] **FA2-5: Complete live regeneration demonstration.** Same-ID regeneration and saved-snapshot replacement passed backend/database and mocked browser tests. A complete *real browser* changed-input → saved-input → regenerate-same-plan → F5 recovery demonstration remains to be recorded. This is still not autonomous missed-session recovery.
- [ ] **FA2-6: Consolidate regression and demo evidence.** Backend 292 passed/12 skipped, frontend 22 passed/2 skipped, rollback-only PG workflow and browser F5 recovery are verified; attach versioned screenshots, API examples and UML/report traceability to the Architectural Release submission.

**FA2 acceptance demonstration:** Open a saved course/task, availability, confirmed commitment → generate → see ranked priorities and no conflicting blocks → refresh → same plan and reasons return → edit and save availability → regenerate → plan and reasons update consistently.

**FA2 modeling/report evidence:** Update FA2 Structural Overview and the existing `Generate and Adapt an Explainable Study Plan` Collaboration Overview; add/complete matching sequence diagram(s), message/operation traceability, persistence and error alternatives, and code/test evidence.

**Coordination:** Provide a stable *read* API contract to Rowan and a course/task selection contract to Zain. Do not take over FA1 PDF extraction, FA3 dashboards, or FA4 recommendation logic.

## 5. Rowan — FA3: Student Experience and Analytics

**Your deliverable:** An actual student-specific dashboard that reflects **persisted** TimeWise state. A visually complete screen filled with static numbers does not satisfy this integration goal.

### Current code to start with

- `frontend/src/pages/MainDashboard.jsx` — overview UI.
- `frontend/src/pages/Dashboard.jsx` — dashboard, reminder-settings, and heatmap prototype; it includes hardcoded sample tasks and heatmap data.
- `frontend/src/components/Layout.jsx` — shared navigation.
- `frontend/src/services/planningApi.js` — course, task and plan API client; coordinate changes to this shared file.

### Required next steps — priority order

- [ ] **FA3-1: Replace hardcoded task/priority data.** Fetch student-owned courses, tasks, and the latest saved study plan. Bind names, deadlines, scores, and blocks from real responses. Do not call the stateless demo endpoint and do not copy data from `TaskPriority.jsx` state.
- [ ] **FA3-2: Implement a useful overview.** At minimum show upcoming deadlines, next study blocks, scheduled minutes (today/selected period), and high-priority work. Show unavailable/no-plan states accurately.
- [ ] **FA3-3: Compute real workload analytics.** Build an actual day/week study-block distribution or heatmap from saved blocks. Calculate totals from timestamped block intervals; handle timezone and midnight boundaries. No fabricated activity counts.
- [ ] **FA3-4: Clarify progress metrics.** A task with `remaining_effort_minutes = 0` can be considered complete; **historical session completion and streaks are not yet stored**. Do not claim a completion rate, reminder sent, or study streak without a genuine data source.
- [ ] **FA3-5: Respect existing reminder limitations.** The UI may allow a *preview of settings*, but email/push/scheduled notifications must be labeled as not yet connected until implemented, persisted, and tested. No false “reminder scheduled” confirmation.
- [ ] **FA3-6: Add empty, loading, API-error and accessibility states.** No course, no tasks, no saved plan, legacy plan with explanations unavailable, and response errors must render gracefully.
- [ ] **FA3-7: Test real integration.** Component/e2e tests plus a live local demo where changing a saved plan changes the dashboard after reload.

**FA3 acceptance demonstration:** Student opens dashboard after FA2 has generated a plan → real top priority and scheduled blocks appear → heatmap matches saved block times → no mock dates or coursework are displayed → regeneration changes the dashboard after refresh. Clear empty state if the student has no plan.

**FA3 contract:** Primarily `GET /api/v1/scheduling-inputs/tasks`, `GET /api/v1/courses`, and `GET /api/v1/planning/plans/latest`. The latest endpoint may return 404. Persisted response fields include `priorities`, `allocations`, `blocks`, `total_scheduled_minutes`, `evaluated_at`, and `explanation_available`. Coordinate with Nawaf before requesting a new analytics endpoint; calculate small derived statistics client-side when safe and reasonable.

**FA3 modeling/report evidence:** FA3 Structural Overview, student-dashboard/load-and-visualize interaction and sequence(s), data provenance for each KPI, screenshot and test evidence. Distinguish **planned** notifications from implemented analytics.

**Avoid editing without coordination:** FA2 priority algorithm, `TaskPriority.jsx`, and FA1 assessment state.

## 6. Zain — FA4: Personalization and Recommendations

**Your deliverable:** A working recommendation *service* and interface, not just static resource cards. The PoC should present grounded resources, a clear ranking reason, a sensible fallback, and feedback that survives refresh.

### Current code to start with

- `frontend/src/pages/ResourceRequest.jsx` and `.css` — existing request/results/feedback interface.
- The page explicitly uses hardcoded courses, tasks, recommendations, and local feedback; no FA4 backend API or persisted feedback is evident in the reviewed source.
- Shared student-owned courses/tasks endpoints already exist; do not create a second academic database.

### Required next steps — priority order

- [ ] **FA4-1: Define a compact recommendation contract.** Request: topic/weak area (required), optional `course_id`/`task_id`, difficulty/need level, preferred format and notes. Response: identified resources with valid source URLs/metadata, relevance ranking, short “why recommended” reasons, and an explicit fallback indicator. Agree on a real, source-backed resource catalog.
- [ ] **FA4-2: Build a backend recommendation slice.** Add a dedicated FA4 application service and FastAPI routes following the existing layered architecture; validate course/task student ownership. **Proposed** endpoints (not currently implemented): `POST /api/v1/resources/recommendations`, `POST /api/v1/resources/feedback`; finalize names with the team before coding.
- [ ] **FA4-3: Ship a defensible minimum ranker.** A transparent keyword/topic match with format preference and explicit fallback is acceptable as an *initial PoC*. If embeddings are ready, add semantic retrieval as an enhancement and evaluate results. **Do not claim an embeddings/ML model if only lexical matching is implemented.**
- [ ] **FA4-4: Persist feedback.** Record the student-owned resource ID, helpful/not helpful or rating, optional reason/comment, and relevant request context. On refresh, show actual saved feedback, not React-only state. Make IDs stable and prevent duplicates on retries.
- [ ] **FA4-5: Replace demo data in the UI.** Load real course/task options; call the recommendation service; render returned resources and explanation reasons; handle no results and service failure. Retain the existing Digital Paper layout.
- [ ] **FA4-6: Create honest data and safety rules.** Use legitimate, valid resource URLs and metadata; do not generate fake citations or imply a paid/private resource is accessible. Do not silently scrape third-party content or send private student notes to an unapproved external model.
- [ ] **FA4-7: Test.** Matching and fallback behavior, format selection, student isolation, invalid requests, persisted feedback, and a live request→recommendations→feedback→refresh demo.

**FA4 acceptance demonstration:** Student selects a real saved course and task, enters a difficult topic → service returns at least one **real source-backed** resource and a reason → student records feedback → refresh → feedback remains. An unmatched topic returns a clearly labeled general fallback or an honest empty state, not fake personalized output.

**FA4 contract:** Read student courses/tasks from existing APIs or repository ports; do not directly edit FA2 task ranking. If recommending based on difficulty or allocations, read a saved plan rather than recalculating FA2 priorities. Separate **learning-resource relevance** from **academic task priority**—these are two different rankings.

**FA4 modeling/report evidence:** FA4 Structural Overview, resource request/retrieval/feedback collaboration and sequence(s), ranking and fallback decision rules, data contracts, and test/demo evidence.

**Avoid editing without coordination:** FA2 scheduler code, FA1 parser, FA3 dashboard, shared auth and Alembic migration history.

## 7. Cross-FA handoff contracts (agree before merging)

| Producer → consumer | Required artifact/data | Owner of change | Validation expected |
|---|---|---|---|
| **FA1 → FA2** | Confirmed assessment → valid student-owned academic task; stable course/assessment/task IDs | Marcel + Nawaf review | Unconfirmed excluded; confirmation produces exactly one schedulable task |
| **FA2 → FA3** | Latest saved plan, priority reasons, blocks, allocations, evaluated time | Nawaf API; Rowan UI | Reload unchanged until regeneration; no stale/demo metrics |
| **FA1/FA2 → FA4** | Student's real course IDs, task IDs and optional weak-topic context | Marcel/Nawaf contract; Zain consumption | No cross-student resource/context linkage |
| **FA4 → FA3** | Optional resource/feedback summary for future dashboard | Zain; Rowan consumer | **Stretch**: only after FA4 minimum slice works |
| **All FAs → Integration** | Tested PR, API payload example, UI screenshot, model update | Each champion | Team can reproduce the working flow locally |

**Proposed minimum saved-plan request:**

```http
PUT /api/v1/planning/plans/{plan_uuid}
Content-Type: application/json
Authorization: Bearer <development token>

{"evaluated_at":"2026-11-09T14:00:00Z","max_block_minutes":60}
```

This request uses **saved** academic tasks, availability and commitments from PostgreSQL. The current API response is not intended to be fabricated from frontend form data. Keep the bearer token in the local development proxy/environment, **never in committed React source**.

### Shared authentication and data-integration contract (S24)

All FA endpoints handling student records should continue depending on
`get_current_student_id()` and checking student ownership in each query.
Do not parse JWTs inside feature modules, infer authorization from an
external subject string, or accept a client-supplied internal student UUID.
The production backend verifies trusted access tokens and resolves an
**already provisioned** external identity to `students.id`. It does not
provide a user-facing login, sign-up, account-linking or cloud deployment.
New installations must run reviewed Alembic migrations; do **not** use
`timewise_dev` as a disposable integration test database.

The current illustrative overview is `docs/TimeWise Software System
Architecture V2.png`, updated for S22–S24. The M8-era image is archived as
`docs/TimeWise System Architecture Diagram V1.png`. The original Visual
Paradigm architecture and deployment diagrams remain authoritative and
require separate S22–S24 consistency review.

### Shared technical rules

1. **One app and one database:** React → FastAPI → PostgreSQL, organized as UI / Application Logic (including API) / Domain / Infrastructure. Keep FA1–FA4 as logical subsystems; do not invent service-to-service calls between nonexistent microservices.
2. **Keep student-scoping server-side:** obtain identity from the authenticated development boundary, never accept an unverified student ID as authorization.
3. **Preserve typed contracts:** UUIDs, timezone-aware datetimes, grade percentages and effort minutes. Validate at API and domain boundaries.
4. **Do not reuse demo mocks in final integration:** `POST /api/v1/demo/planning/generate`, static dashboard arrays, and the FA4 resource fixtures are prototype aids only.
5. **Respect source ownership:** send an interface proposal/review request before modifying another champion's core file. Shared `planningApi.js`, `App.jsx`, database migrations and `backend/app/main.py` require coordination.
6. **No silent DB changes:** coordinate every new migration; use a separate local database or explicit safeguarded integration tests. No one runs destructive migrations, reset scripts, or cleanup against another person's valuable development data.
7. **No hidden secrets:** do not commit `.env`, API tokens, student data, `.dump` files, virtual environments, or generated files. Setup details are in `docs/setup/LOCAL_DEVELOPMENT.md`.
8. **Design ↔ code alignment:** when a service or endpoint changes, update the relevant FA structural/interaction model and traceability evidence. Existing `docs/architecture/model-traceability.md` reflects an older snapshot and needs a controlled update after integration.

## 8. Shared Architectural Release deliverables

The team must integrate code **and** assignment artifacts. The percentages below are the Architectural Release section weights previously recorded by the team; verify them against the posted professor rubric before final submission.

| Section | Weight | Responsible coordination | Every champion must contribute |
|---|---:|---|---|
| I — Software Architecture | 15% | Nawaf architecture integration; all champions review | FA Structural Overview, exposed interfaces, dependencies, real vs planned classification |
| II — Detailed Design / Interaction Model | 15% | Nawaf model integration; each FA champion | Collaboration(s), matching sequence diagram(s), method responsibilities, alternative/error flows |
| III — Deployment Model | 10% | Team-assigned deployment owner; Nawaf reviews code-to-model alignment | Actual node/runtime dependencies and any FA service dependencies; distinguish local from proposed cloud |
| IV — PSPI | 40% | **All four**, integrated TimeWise-PoC | Working FA vertical slice, tests, and demo; no unreviewed mocks posing as implementation |
| V — Project Plan Update | 10% | Marcel product coordination + Rowan Scrum coordination; risk evidence Nawaf | Jira status, iteration evidence, remaining work, blockers, actual vs planned progress |
| VI — Capstone Report Update | 10% | Each writes FA contribution; team consolidates | Architecture, implementation, test outcomes, limitations, individual contribution and screenshots |

### Visual Paradigm / VPository checklist

- [ ] Each champion reviews their **FA's existing** Design Model package and Structural Overview instead of creating a parallel diagram hierarchy.
- [ ] Every FA documents its main collaboration flow; provide matching interactions/sequence diagrams as required by the professor's rubric and existing approved model. **This list does not claim one sequence diagram per FA is enough for grading.**
- [ ] Keep the formal **Domain Model** conceptual; do not insert SQLAlchemy tables/controllers just because they are implementation classes.
- [ ] Verify the top-level `Software System Architecture` consistency, with four logical layers and FA1–FA4 subsystem boundaries.
- [ ] Deployment Model reflects **currently running** browser, host React/Vite, host FastAPI, Docker PostgreSQL and named volume. Cloud services remain **planned** until deployed and evidenced.
- [ ] Coordinate VPository package edits and review/commit; do not assume a diagram is final because it renders locally.
- [ ] Record model-to-code references and clarify unimplemented portions as *Planned*.

## 9. Suggested coordination order (proposed, not professor-assigned dates)

**Working target:** integration review before the team's expected Week 10 / approximately November 17, 2026 hand-in; verify the actual due date and meeting times.

| Order | Activity | Owner(s) | Exit condition |
|---|---|---|---|
| **A — Immediately** | Confirm ownership, interface names, branch bases, demo scenario, FA1→FA2 contract | All; Nawaf coordinates technical contract | No two people independently rewriting the same feature |
| **B — Parallel feature work** | FA1 persistent assessment/manual confirmation; FA3 live plan-backed dashboard; FA4 service+fallback+feedback; FA2 adaptive recovery/model traceability (M8 React + PostgreSQL already integrated) | Each FA champion | Each has its own tested vertical slice and documented blockers |
| **C — Integration window** | Merge reviewed PRs into `develop`; run entire FA1→FA2→FA3→FA4 scenario | All | One reproducible application, no hardcoded results for the demonstrated flow |
| **D — Model/report freeze** | VPository modeling, deployment diagram, Jira/PMP/RMP, capstone report, screenshots | All; designated coordinators | Evidence and documentation match **what really runs** |

**Minimum viable fallback if time is tight:** Prioritize persistent *manual* FA1 confirmation over sophisticated PDF parsing; live FA3 analytics over unimplemented reminders; deterministic, real-resource FA4 matching over an untested embedding pipeline; verified FA2 regeneration over speculative autonomous recovery. Mark deferred capabilities explicitly.

## 10. Git, Jira, review and testing rules

1. **Team integration branch:** PRs go to `develop`; `main` remains reviewed/stable. Create independent task-specific branches from synchronized `develop` (M8 merged in PR #9 at `7a45b86` as of November 9). FA3/FA4 should consume the now-merged persistent planning endpoints; review future contract changes before merging.
2. **Issue tracking:** Use existing team PBIs/subtasks where possible, including [TIM-37](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-37) (architecture), [TIM-176](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-176) (scheduling integration), [TIM-177](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-177) (intake integration), [TIM-178](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-178) (experience integration), and [TIM-179](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-179) (recommendations integration). **Links are reference anchors, not verified current statuses or guaranteed ownership assignments.** Do not create duplicates without checking Jira.
3. **PR description must contain:** implemented behavior, files touched, API request/response sample, tests run + results, screenshots if UI, UML/traceability impact, limitations, Jira issue, and reviewer.
4. **Backend safety check:** `cd backend && .venv/Scripts/python.exe -m pytest -q` on Windows (adapt Python executable for other systems). PostgreSQL tests require an explicitly approved isolated test DB and reviewed cleanup. Skipped tests are not passed tests.
5. **Frontend safety check:** `npm --prefix frontend run build`; run appropriate Playwright specs per `frontend/playwright.config.js` and local API setup.
6. **Team code review:** At least one other champion reviews cross-FA API contracts and database migrations before merge.
7. **Daily progress format:** `FA / issue / done with evidence / next task / blocker / review needed`. Record meaningful Jira transitions; don't equate code written with integration verified.

## 11. Final demo script — shared acceptance

- [ ] Start the documented local stack. Show `/api/v1/health` and the actual student-scoped app (no secrets on screen).
- [ ] **Marcel:** add a real course and assessment, review/confirm it, and show persistence after refresh; if PDF extraction works, show one candidate that required correction.
- [ ] **Nawaf:** show the assessment's schedulable task and saved availability/commitments; generate explainable rankings and a non-overlapping plan; reload and regenerate after a saved change.
- [ ] **Rowan:** open dashboard; show a workload view and study-block analytics built from the just-generated plan, not static data.
- [ ] **Zain:** request a topic-specific resource for the course/task, show a real recommended URL and rationale, record feedback, and verify it persists.
- [ ] Show how the app handles **no plan**, **no recommendation**, **invalid input**, and an **unconfirmed assessment** without claiming unsupported functionality.
- [ ] Show the architectural/deployment model and point to corresponding repository files and tests.
- [ ] Record actual successes, failures, and remaining limitations in the Capstone Report and Jira; do not call incomplete areas “Done.”

## 12. Required one-message acknowledgement from each champion

To avoid confusion, each champion should reply in the team channel using this format:

```text
FA / Owner:
Jira item(s) I'm taking:
Minimum feature I will demonstrate:
Files / API interface I expect to own:
Dependencies I need from another FA:
Tests and Visual Paradigm deliverables:
Current blocker, if any:
```

Once the team agrees, update the assigned Jira issues and maintain this file at `docs/team/TimeWise_Architectural_Release_Team_Handoff.md`. The handoff is a shared coordination reference; **Jira, the approved rubric, and VPository remain authoritative for assessment tracking and UML artifacts.**

---

### Source/evidence notes

- **Historical source:** Original 164-file source dump (November 9, 00:03 local) at `a6b2a36`; later 167-file dump (November 9, 00:59 local) captured the M8.3 working files before commit.
- **Post-M8 evidence:** commits `ec4ae8c`, `6e31677`, `aab715d` merged through PR #9 at `7a45b86`; 292 backend tests passed (12 skipped), 22 browser tests passed (2 skipped), S21.12S rollback-only PostgreSQL verification passed, and real React persistent generation plus F5 recovery were observed. The unrun/skipped test categories are not counted as passes.
- **Documentation alignment:** `README.md` and `docs/architecture/model-traceability.md` were refreshed after PR #9; reconcile them with the authoritative VPository model before final submission.
- **Scope control:** Proposed FA1/FA4 endpoints and coordination dates in this document are **implementation recommendations**, not existing routes or a claim of professor-required features.
