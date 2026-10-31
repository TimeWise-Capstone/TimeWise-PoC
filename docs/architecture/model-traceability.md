# Architectural Release model-to-code traceability — draft

**Source of truth:** Shared Visual Paradigm VPository; this Markdown is only a review companion.

## Logical structure

- **TIM-37 / Part I:** class diagram **`Software System Architecture`**, class-diagram subsystem structural overviews, and rationale for system classification/reference architecture/layering.
- **Detailed Design / Interaction:** class structures, collaborations, sequence diagrams, and explicit public interfaces for key end-to-end scenarios.
- **Deployment Model:** nodes/artifacts for browser, frontend server, API server and PostgreSQL in a **local development** configuration; AWS target only as a planned deployment until verified.
- **PSPI:** code and tests that demonstrate architecturally significant interactions, not only wireframes.

| Design subject | UML / VP target | Planned code location | Jira implementation |
| --- | --- | --- | --- |
| Common UI shell | UI-layer structure; system overview | `frontend/src/components/Layout.jsx` | Shared |
| Validated academic data | FA1 overview + confirm-data sequence | `backend/app/modules/intake/` | TIM-177 |
| Explainable priority calculation | FA2 overview + generate-plan sequence | `backend/app/modules/planning/` | TIM-176 |
| Workload/progress dashboard | FA3 subsystem overview | `backend/app/modules/analytics/` | TIM-178 |
| Resources/feedback | FA4 subsystem overview | `backend/app/modules/recommendations/` | TIM-179 |
| Persistence/user access | Shared data/access diagrams | `backend/app/infrastructure/` | Cross-cutting |
| Deployment | UML Deployment diagram | future Docker/AWS configurations | Separate release work |

## Review checklist before coding FA services

- [ ] Compare `Software System Architecture` proposal with existing actual VP model and confirm layer names and associations.
- [ ] Verify FA2 eight concepts/nine associations against finalized Domain Model (not fully available in this snapshot).
- [ ] Decide common assessment fields: due date timezone, weighting, effort, difficulty, confirmed state, ownership.
- [ ] Freeze proposed HTTP contract before separate FA branches depend on it.
- [ ] Define user-scoped authorization before data endpoints are implemented.
- [ ] Review the design as a team and record VPository/Jira references.

The `.puml` files under `diagrams/` are **optional draft blueprints only**, not graded Visual Paradigm artifacts.
