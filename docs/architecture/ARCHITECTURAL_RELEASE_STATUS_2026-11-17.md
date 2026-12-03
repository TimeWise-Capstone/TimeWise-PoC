# TimeWise — Architectural Release Integrated-Source Status

> **Later S25 validation on November 17:** The `de5af28` material below is a historical *source-only* checkpoint, not the final local stabilization state. FA1 persistent assessment CRUD and confirmation-to-FA2 task creation are now implemented in the later `0769ac63` baseline, and the edit persistence bug is fixed on the unmerged stabilization branch. Local verification: **417 backend passed, 14 skipped; 43 Playwright passed; frontend build passed; local PostgreSQL at `a4f7c2e91b3d` with 43 resources; assessment edits survived refresh; feedback retrieval succeeded**. The latest saved plan had **0 blocks**; full nonzero-block current-input acceptance, owner sign-off and independent-user evaluation remain pending. Refer to [S25 validation](S25_VALIDATION_2026-11-17.md) before citing any older implementation-state table below.

**Course:** Sheridan College INFO 49635 — Capstone
**Checkpoint:** November 17, 2026
**Source:** clean `develop` at `de5af28eb0b6f81305e31d96d673d4ac5e4f12ea`
**Manifest:** `full_src_dump_2026-11-17_13-08-28.manifest.json`, 212 repository-relative text files
**Purpose:** Reconcile implementation, architecture, testing and report claims without assuming incomplete work is accepted.

## 1. Evidence boundary

This is a **static integrated-source reconciliation**, supplemented by earlier independently reported isolated backend/regression checks. It is **not** a direct inspection of the live GitHub PR approvals, VPository approval state, active PostgreSQL contents, CI workflow, public AWS deployment or students' real browser sessions. A clean Git tree means only that the snapshot had no uncommitted changes; it does not establish all features are complete.

The previous November 17 `41097b7` snapshot contained 209 text files. The later `de5af28` snapshot contains 212. The changes between these snapshots were the two FA3 dashboard pages plus three new FA3 Playwright files. The FA4 recommendation integration was already present in the earlier checkpoint; FA1/FA2 source did not change in this comparison.

## 2. Implementation classification

| Area | Implemented in the reviewed source | Missing or not fully verified |
| --- | --- | --- |
| **FA1 — Marcel** | Student-owned course read/save API + React page; assessment domain, confirmation service and repository | React/API persistent assessment create/edit/confirm; FA1 confirmed assessment → FA2 task workflow; real PDF extraction |
| **FA2 — Nawaf** | Deterministic deadline/weight/effort/difficulty/capacity priorities; feasibility and allocation; student-owned scheduling inputs; persistent explainable plans and F5 recovery | Missed-session adaptive recovery, manual block edit, acceptance; new end-to-end change/regenerate/F5 run |
| **FA3 — Rowan** | `/` and `/analytics` load saved courses, tasks and latest study plan; derive queue, upcoming blocks, scheduled minutes and seven-day workload heatmap | Historical completed sessions and adherence, reminder delivery, separately executed 19-case mocked Playwright suite and live browser acceptance |
| **FA4 — Zain** | FastAPI recommendation and feedback endpoints; student-owned course/task context; deterministic lexical ranking, explicit fallback, curated catalog and feedback persistence; React requests | Embeddings/semantic ML, feedback-driven ranking, verified FA4 PostgreSQL migration and full browser/PostgreSQL acceptance |
| **Shared** | Four-layer modular monolith, app-scoped SQLAlchemy sessions, student-scoped APIs, S23 PostgreSQL row locking, S24 provider-neutral OIDC foundation | Production frontend PKCE login, live IdP/account provisioning, public cloud runtime and operational acceptance |

## 3. Concrete implementation references

- **FA1:** `backend/app/api/v1/courses.py`; `backend/app/application/intake/assessment_service.py`; `backend/app/application/planning/assessment_inputs.py`; `frontend/src/pages/AcademicIntake.jsx`. **No authenticated assessment router is registered by `backend/app/main.py` in this checkpoint.**
- **FA2:** `backend/app/api/v1/persistent_planning.py`; `backend/app/api/v1/scheduling_inputs.py`; `backend/app/application/planning/persistent_planning.py`; `backend/app/domain/planning/`; `frontend/src/pages/TaskPriority.jsx`.
- **FA3:** `frontend/src/pages/Dashboard.jsx`; `frontend/src/pages/MainDashboard.jsx`; `frontend/src/services/planningApi.js`; tests: `frontend/e2e/fa3-dashboard.spec.js`, `fa3-home.spec.js`, `fa3-responsive.spec.js`.
- **FA4:** `backend/app/api/v1/resources.py`; `backend/app/application/resources/`; `backend/app/infrastructure/repositories/resource_catalog.py`; `resource_feedback_repository.py`; `backend/migrations/versions/a4f7c2e91b3d_add_fa4_learning_resources.py`; `frontend/src/services/resourceApi.js`; `frontend/src/pages/ResourceRequest.jsx`.
- **Shared identity and deployment:** `backend/app/api/v1/auth.py`; `backend/app/security/`; `backend/app/main.py`; `compose.yaml`; `docs/setup/LOCAL_DEVELOPMENT.md`.

## 4. Verification evidence and what it means

| Evidence | Observation | Interpret conservatively |
| --- | --- | --- |
| November 17 isolated backend regression | **395 passed, 14 skipped** | Supports backend stability; skipped cases and full PostgreSQL acceptance not covered |
| FA3 mocked Playwright specifications | **19 defined cases**: 9 dashboard, 4 home, 6 viewport cases | Authored tests only; **not recorded as passed** in this checkpoint |
| FA4 application/infrastructure tests | Source includes recommendation and HTTP tests; prior isolated backend suite passed | Does not replace live PostgreSQL/browser request → feedback → refresh |
| FA4 migration | `a4f7c2e91b3d` seeds a curated catalogue; earlier isolated SQLite migration reported | Does **not** prove migration applied to `timewise_dev` or any team database |
| M8 historical browser/PostgreSQL evidence | November 9 verified saved 120-minute plan, snapshot recovery after F5 | Narrow previous development-student demonstration, not full multi-user acceptance |
| S24 historical PostgreSQL evidence | `61bb8a94db37` verified in isolated `timewise_s23_test` | Not evidence of production IdP or migration of protected `timewise_dev` |
| Build/Playwright/CI at `de5af28` | No new validated run supplied in this source-only snapshot | **Pending** evidence from actual Windows checkout |
| VPository and deployment | Model source and production deployment not included in dump | Current approved diagrams and public cloud environment not certified here |

## 5. High-priority finishing checklist

- [ ] **Marcel:** confirm whether FA1 assessment implementation exists on a separate unmerged branch; if not, document the incomplete manual assessment confirmation path accurately.
- [ ] **Rowan:** run the frontend build and FA3 Playwright tests; demonstrate dashboard reflecting a real saved FA2 plan after refresh; save terminal/browser evidence.
- [ ] **Zain:** on a reviewed, disposable/approved PostgreSQL target, verify the FA4 migration; request resources, record feedback and recover it after refresh. Do not alter protected `timewise_dev` without review and backup.
- [ ] **Nawaf:** protect FA2's working path; reconcile model/diagram descriptions and the Capstone Report with the accurate implementation boundaries.
- [ ] **Team:** verify an integrated student-owned workflow, appropriate authorization, source-to-model links, Jira statuses and the final VPository revision.
- [ ] **Team:** update the Test Plan outcomes from actual logs, not inferred source structure; obtain coordinator approval before marking any release work accepted.

## 6. Language for the Capstone Report

> At the Architectural Release checkpoint, TimeWise provides a working deterministic and explainable study-planning subsystem backed by persistent academic tasks and scheduling constraints; an API-backed dashboard and scheduled-workload heatmap; and a curated learning-resource recommendation and feedback service. Academic course persistence is implemented, while the complete assessment confirmation-to-scheduling flow, advanced adaptive recovery, longitudinal adherence analytics, machine-learning-based personalization, production authentication and public cloud deployment remain outstanding. The current implementation is a local proof of concept, not a completed production system.

This summary must be updated if additional tested code is integrated after `de5af28`. The authoritative project architecture and interaction diagrams live in the team's **Visual Paradigm/VPository**, not this Markdown report.
