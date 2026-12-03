# TimeWise — S25 Local Stabilization and Integration Verification

**Date:** November 17, 2026
**Working branch:** `fix/fa1-assessment-persistence-and-acceptance` (based on `develop` at `0769ac63`)
**Status:** Local development verification recorded; **PR not yet merged; FA-owner and independent-user acceptance pending**.

## Changes under review

- FA1 draft assessment edits now call the assessment repository save operation; application and HTTP regression tests cover persistence and the confirmed assessment to FA2 task handoff.
- Academic Intake Playwright mock now handles per-course assessment list retrieval.
- Two obsolete browser assumptions were replaced by stateless live scheduling-API checks. Persistent React planning remains covered by its separate mocked browser tests.
- The API contract inventory covers **20 always-registered application routes** and one conditional development-only scheduling route.

## Executed local evidence

| Verification | November 17 observed result | Evidence boundary |
| --- | --- | --- |
| Backend `pytest -q` | **417 passed; 14 skipped; 1 Starlette deprecation warning** | 14 opt-in PostgreSQL tests not executed in this run |
| Frontend Vite production build | **Passed**, 48 modules transformed | Build, not public deployment |
| Chromium Playwright suite | **43 passed** | Mostly mocked browser tests; 2 stateless real scheduler API checks, not 43 database E2E runs |
| Local proxy/API | Health, courses, tasks and feedback endpoints: **HTTP 200** | Authenticated local-demo configuration |
| PostgreSQL migration | Backed-up `timewise_dev` upgraded `fd390b61a824` → `61bb8a94db37` → `a4f7c2e91b3d` | Verified local developer database; not production |
| FA4 catalogue | **43 resources** after migration | Curated keyword-ranking resources, not semantic embeddings |
| FA1 assessment edit | User reported edited values survived refresh | Local manual developer check; no independent-user record |
| FA4 feedback | **1 saved feedback record** returned by the API | Retrieval verified; full independent browser acceptance pending |
| Latest saved FA2 plan | 1 priority, 1 allocation, **0 study blocks and 0 scheduled minutes**, explanation available | Nonzero-block regeneration for current data remains unverified |

## Outstanding acceptance and scope boundaries

- Confirmed-assessment to FA2 task creation is covered by regression tests; retain direct live task-ID/field linkage evidence before claiming complete cross-FA acceptance.
- The latest zero-block plan is a valid observed result, **not proof** of non-overlapping nonzero study allocations on current future availability.
- PDF extraction, missed-session autonomous recovery, completed-session adherence, real reminders, ML embeddings, production login/cloud deployment and independent-user validation remain outside current verified implementation.
- FA champions must review their contract rows and the current Visual Paradigm/UML models before formal release acceptance. This file is **not** a team sign-off or an official grade.

## Supporting references

- `docs/architecture/API_CONTRACT_MATRIX.md` — route contracts, validation and cross-FA interfaces.
- `docs/testing/ARCHITECTURAL_RELEASE_TEST_PLAN.md` — test plan and checkpoint evidence.
- `docs/architecture/model-traceability.md` — design-to-code mapping, subject to VPository review.
- Local test outputs are in the developer's terminal history; attach sanitized logs/screenshots to the agreed Jira issues before acceptance.
