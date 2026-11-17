# TimeWise — Architectural Release Test Plan (Working Baseline)

**Checkpoint:** November 17, 2026
**Reference:** clean `develop` at `de5af28eb0b6f81305e31d96d673d4ac5e4f12ea`
**Coordinator:** To be confirmed by the team; FA owners provide case-specific evidence.
**Status:** Test-plan baseline, **not a signed-off acceptance report**.

## 1. Purpose and acceptance boundary

Define how the team verifies implemented functional-area workflows, API contracts, student ownership, time-zone handling, persistence and error states. The Capstone Report should summarize **executed** results, while this plan records the scenarios and where their evidence is stored. An authored test is not a passing test; source integration is not live database acceptance.

Out of scope as completed features: production AWS deployment, live OIDC/PKCE login, fully autonomous PDF extraction, adaptive missed-session recovery, reminder sending, machine-learned embeddings and longitudinal session-adherence analytics. These are requirements for later iterations, not passing acceptance cases at this checkpoint.

## 2. Test environment and safety

- **Local browser:** React/Vite frontend with the documented FastAPI proxy configuration; never put a demo bearer token in committed React source.
- **Backend:** Python/pytest against isolated fixtures; `python -m pytest -q` from `backend/`.
- **Database:** PostgreSQL 18 for approved integration tests only; review Alembic heads, fixtures and backup before migrations. Do not migrate, truncate or reset `timewise_dev` merely to run this plan.
- **Frontend:** `npm --prefix frontend run build` and the Playwright suite with its documented server/test configuration. Mocked API tests must be labelled **mocked**.
- **Privacy/security:** Use synthetic student records and no live credentials or private academic data in evidence screenshots.

## 3. Case matrix

| ID | Workflow | Expected outcome | Evidence status at checkpoint |
| --- | --- | --- | --- |
| FA1-01 | Save and reload a course | Same student retrieves course; another student cannot access it | Course API/backend test coverage exists; live cross-FA run pending |
| FA1-02 | Create, edit and confirm an assessment | Assessment persists after refresh; confirmation gates FA2 intake | **Not fully implemented; cannot pass as current end-to-end case** |
| FA1-03 | Upload, extract, review and confirm PDF candidate | Candidate is corrected and explicitly confirmed before scheduling | **Planned, not implemented** |
| FA2-01 | Rank tasks and explain scores | Deterministic contribution reasons and stable priority order | Backend tests implemented and part of passing isolated suite |
| FA2-02 | Allocate feasible time | No scheduled block overlaps confirmed commitments or exceeds deadline/capacity | Backend tests implemented; historical PostgreSQL evidence exists |
| FA2-03 | Generate, reload and regenerate a persistent plan | Saved blocks, priority reasons and allocations persist after F5 | Historical November 9 single-student PostgreSQL/browser demonstration; new full scenario pending |
| FA2-04 | Missed-session adaptive recovery and manual adjustment | Recovery respects availability and student decisions | **Planned, not implemented** |
| FA3-01 | Dashboard uses saved courses, tasks and plan | Values match APIs, not hardcoded sample data | New mocked Playwright spec exists; **execution pending** |
| FA3-02 | Missing plan and API failure | Accessible empty, error and partial-data states | New mocked Playwright spec exists; **execution pending** |
| FA3-03 | Seven-day heatmap and responsive views | Scheduled-minute totals split across midnight; no horizontal overflow at phone/tablet/desktop | New mocked Playwright specs exist; **execution pending** |
| FA3-04 | Completed-session adherence/reminders | Persisted completion records and actual delivery | **Planned, not implemented** |
| FA4-01 | Request relevant resources | Typed authenticated response, deterministic ranking and source URLs | Backend test coverage exists; live browser/PostgreSQL evidence pending |
| FA4-02 | Unmatched topic | Explicitly identified general fallback, not fabricated personalized match | Backend test coverage exists; live browser/PostgreSQL evidence pending |
| FA4-03 | Save feedback and reload | Student-scoped feedback persists, no duplicate per resource | Backend test coverage exists; PostgreSQL/browser round-trip pending |
| SEC-01 | Student authorization isolation | Missing/invalid token rejected; cross-student IDs hidden | Backend security coverage exists; production IdP setup not complete |
| DB-01 | Apply FA4 migration in safe test database | Schema at `a4f7c2e91b3d`, active curated catalogue available | Isolated SQLite migration reported; **PostgreSQL verification pending** |
| SYS-01 | FA1 → FA2 → FA3/FA4 demonstration | A confirmed assessment drives real plan, dashboard and resource context | **Blocked by missing FA1 assessment API/handoff** |

## 4. Reported verification history (not newly rerun by this plan)

- **November 9 M8:** single development-student live React → FastAPI → PostgreSQL generation and F5 recovery, 120 minutes/two blocks; previously reported backend/Playwright regressions. This does not substitute for FA1/FA3/FA4 acceptance.
- **November 12 S24:** 354 passing backend tests and 14 skipped; separate isolated PostgreSQL identity-mapping test against `timewise_s23_test`.
- **November 17 source review:** an isolated backend suite reported **395 passed, 14 skipped**. This source dump includes **19 defined FA3 Playwright cases**; **no new passing browser run** is established here.
- **PostgreSQL caution:** earlier isolated SQLite migration evidence does not establish that the FA4 schema migration has been run on any protected or production PostgreSQL database.

## 5. Execution log and traceability

For each executed case, record: **case ID, tester, date/time, source commit, environment/database, command or UI steps, expected result, actual result, pass/fail/skip, screenshot/log location, and Jira issue**. Keep private tokens, student identifiers and production credentials out of shared evidence.

| Checkpoint | Outcome | Evidence link / owner |
| --- | --- | --- |
| Backend regression at `de5af28` | Previously reported: 395 passed, 14 skipped | Attach preserved output / Nawaf or test coordinator |
| FA3 mocked Playwright at `de5af28` | **Not yet recorded as run** | Rowan |
| Frontend production build at `de5af28` | **Not yet recorded as run** | Rowan |
| FA4 browser + PostgreSQL feedback round trip | **Pending** | Zain |
| FA1 persisted assessment flow | **Not integrated** | Marcel |
| Full workflow, model and report sign-off | **Pending** | Team / release coordinator |

## 6. Acceptance criteria and ownership

- All claims in the Capstone Report must be reproducible and bounded to the tested environment; no skipped test is a pass.
- FA owners validate their workflow, identify deferred requirements and attach reproducible evidence to the existing Jira issues.
- Cross-functional student-owned data must be consistent through the shared APIs; do not confuse a UI preview or mock with server persistence.
- A coordinator reviews results and reconciles them with the Visual Paradigm models before any final acceptance declaration.
