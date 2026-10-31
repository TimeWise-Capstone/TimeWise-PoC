# TimeWise — Integrated Proof of Concept

**Sheridan College · INFO 49635 · Architectural Release**

This repository is the **development foundation** for the integrated TimeWise PoC. It is intended to evolve into the final TimeWise application, not a disposable demo.

## Current status

**M0 — Architecture + frontend preservation (starter snapshot).** The source is copied from the Inception React/Vite PSPI archive. Frontend pages presently use **mock/static data**, and the backend and database **have not yet been implemented**. Do not describe the system as a working end-to-end application until later milestones are tested.

The GitHub repository may have changed since this packaged snapshot; compare the contents against the current `PSPI` branch before merging.

## Functional areas

| Area | Champion | Architectural responsibility |
| --- | --- | --- |
| FA1 | Marcel | Courses, assessments, confirmation, availability |
| FA2 | Nawaf | Deterministic priorities, study plans, explanations, recovery |
| FA3 | Rowan | Student dashboard, workload visualization, analytics |
| FA4 | Zain | Contextual learning resources and personalization |

## Planned architecture (pending team + Visual Paradigm review)

**Modular monolith** with four *logical* layers:

1. **UI:** React 18/Vite 5, preserving the existing digital-paper visual design.
2. **Application Logic:** FastAPI routers + request validation + authorization + FA1–FA4 orchestration.
3. **Domain:** Framework-independent academic validation rules, prioritization, schedule feasibility, recommendation-ranking policy.
4. **Infrastructure:** Repositories/SQLAlchemy, PostgreSQL, integrations and configuration.

**Important:** The API transport/controller is a *boundary within Application Logic*, not a separate top-level logical layer in our Visual Paradigm model. The domain should depend on abstractions, not FastAPI or SQLAlchemy.

See [Architecture decision record](docs/architecture/ADR-001-layered-modular-monolith.md) and [Model traceability](docs/architecture/model-traceability.md).

## Local frontend (the only runnable application at M0)

```powershell
cd frontend
npm ci
npm run dev
```

Open the URL printed by Vite. Verify Dashboard, Courses, Study Plan, Analytics, Resources, navigation, and responsive layout. The frontend is **not connected to an API** at M0.

Check a production build:

```powershell
npm run build
```

Verify the imported file structure using Python (does not install npm dependencies):

```powershell
python scripts/check_m0_baseline.py
```

## Development and merging

- `main`: stable reviewed milestones; do not push directly.
- `develop`: integrated work under review/test.
- Short-lived branches from `develop`, with PRs targeting `develop` (example: `chore/m0-architecture-frontend-baseline`).
- No cross-functional page changes without review by the responsible champion.
- Do not commit `.env` secrets, caches, database dumps, `node_modules/`, or `dist/`.

## Roadmap / Jira

- **M0:** Architectural decision baseline, unchanged frontend import, smoke checks (**this starter**).
- **M1:** FastAPI health API, schema and authorization foundation (planned).
- **M2:** FA1 real confirmed academic data + persistence, [TIM-177](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-177) (planned).
- **M3:** FA2 deterministic priority API + integration, [TIM-176](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-176) (planned).
- **M4:** FA3 live dashboard, [TIM-178](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-178) (planned).
- **M5:** FA4 resource catalogue retrieval and feedback, [TIM-179](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-179) (planned).
- **M6:** End-to-end tests, security verification, UML/design/deployment synchronization (planned).

Software Architecture model coordination: [TIM-37](https://sheridancollege-team-zwaqthlv.atlassian.net/browse/TIM-37).

The historical Inception PSPI is preserved in the team's separate `PSPI` repository; the `docs/inception-reference/` folder includes the source archive's README and wireframe references for provenance, not formal Visual Paradigm model replacements.
