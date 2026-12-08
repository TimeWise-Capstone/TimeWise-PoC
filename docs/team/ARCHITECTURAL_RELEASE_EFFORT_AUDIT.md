# Architectural Release — Estimate and Effort Audit

**Jira:** TIM-219 (reconcile baseline and estimates), TIM-220 (audit effort, work comments,
incomplete work and RMP alignment), under TIM-181
**Audited:** December 8, 2026, from Jira (all 71 issues labelled `architectural-release`)
**Prepared by:** Rowan McFaul

This is a snapshot of what Jira records. It does not change any estimate or worklog; the owner
of each item is responsible for correcting their own entries.

Update (December 8): Rowan logged retrospective hours on TIM-188, TIM-198–200 and
TIM-210–212 (25.5 h, reconstructed from git commits and sprint dates). The figures below
include them.

## 1. Scope

| Item | Count |
| --- | --- |
| Tasks (story-pointed) | 19 |
| Dev subtasks (hour-estimated) | 50 |
| Risks (PRM) | 2 |
| **Total** | **71** |
| Done | 58 |
| Still open (To Do / Design / Test) | 11 tasks and subtasks |
| Risks in Monitoring | 2 |

## 2. Estimate vs logged effort by owner

| Owner | Tasks | Story points | Subtasks | Estimated hours (subtasks) | Logged hours | Items with any worklog | Done items with no worklog |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Marcel | 4 | 29 | 11 | 49 | 13.0 | 7 / 15 | 2 |
| Nawaf | 5 | 34 | 10 | 42 | 0.0 | 0 / 15 | 15 |
| Rowan | 4 | 26 | 10 | 40 | 25.5 | 7 / 14 | 2 |
| Zain | 6 | 36 | 19 | 65 | 45.0 | 12 / 25 | 13 |
| **Team** | **19** | **125** | **50** | **196** | **83.5** | **26 / 69** | **32** |

**Finding:** estimates are complete (every task has story points; 46 of 50 subtasks have an hour
estimate). Actual effort is largely unrecorded: only 83.5 of an estimated 196 hours are logged,
and 32 Done items have no worklog at all.

Where both an estimate and a worklog exist (17 subtasks), logged time was usually at or below
the estimate (e.g. TIM-208: 6 h estimated, 1.9 h logged; TIM-191: 4 h estimated, 6 h logged).
That sample is too small and too uneven to recalibrate estimates from.

## 3. Task-level baseline

| Task | Owner | Status | SP | Subtask est. h | Logged h | Subtasks done | Sprints |
| --- | --- | --- | --- | --- | --- | --- | --- |
| TIM-37 Software architecture and design model | Nawaf | Done | 8 | — | 0 | 0/0 | I7–I9 |
| TIM-38 API and cross-subsystem integration contracts | Nawaf | Done | 5 | 8 | 0 | 2/2 | I8–I9 |
| TIM-39 UML deployment model | Zain | Done | 5 | 12 | 0 | 3/3 | I7–I9 |
| TIM-168 FA1 subsystem structural overview | Marcel | Design | 5 | 7 | 1.3 | 1/2 | I7–I11 |
| TIM-169 FA2 subsystem structural overview | Nawaf | Done | 5 | 7 | 0 | 2/2 | I7–I9 |
| TIM-170 FA3 subsystem structural overview | Rowan | Test | 5 | 7 | 0 | 1/2 | I7–I11 |
| TIM-171 FA4 subsystem structural overview | Zain | Done | 5 | 7 | 9.0 | 2/2 | I7–I8 |
| TIM-172 FA1 use-case collaboration and interaction | Marcel | Done | 8 | 11 | 3.8 | 3/3 | I8–I10 |
| TIM-173 FA2 use-case collaboration and interaction | Nawaf | Done | 8 | 11 | 0 | 3/3 | I8–I9 |
| TIM-174 FA3 use-case collaboration and interaction | Rowan | Done | 8 | 11 | 10.5 | 3/3 | I8 |
| TIM-175 FA4 use-case collaboration and interaction | Zain | Done | 8 | 11 | 9.0 | 3/3 | I8 |
| TIM-176 FA2 priority calculation backend | Nawaf | Done | 8 | 16 | 0 | 3/3 | I9 |
| TIM-177 FA1 confirmed data and persistence | Marcel | Done | 8 | 16 | 7.8 | 3/3 | I9–I10 |
| TIM-178 FA3 live workload dashboard | Rowan | Done | 8 | 14 | 12.5 | 3/3 | I9–I11 |
| TIM-179 FA4 learning-resource retrieval | Zain | Done | 8 | 16 | 12.0 | 4/4 | I8 |
| TIM-180 Architectural Release Capstone Report | Marcel | To Do | 8 | 15 | 5.0 | 1/4 | I9–I11 |
| TIM-181 Release plan, estimates, traceability, evidence | Rowan | To Do | 5 | 8 | 0 | 1/3 | I6–I11 |
| TIM-182 Security, NFR and cross-cutting validation | Zain | Done | 5 | 10 | 10.0 | 2/2 | I8–I11 |
| TIM-183 Deployment model and reproducible runtime | Zain | Done | 5 | 9 | 0 | 2/2 | I7–I8 |

**Carry-over:** TIM-168, TIM-170 and TIM-181 have been carried across five iterations
(I7–I11), and TIM-180 across three. These are the release's planning risk items.

## 4. Gaps and actions

| Gap | Items | Action | Owner |
| --- | --- | --- | --- |
| Done items with no logged effort | 32 (Nawaf 15, Zain 13, Marcel 2, Rowan 2 parent tasks whose time is logged on their subtasks) | Log actual hours on each Done item | Each owner |
| Subtasks without an hour estimate | TIM-230, TIM-231, TIM-234, TIM-236 | Add the estimate retrospectively or note "not estimated" | Zain |
| Open items with no work comments | TIM-180, TIM-184, TIM-216, TIM-217, TIM-218 | Add a progress comment (done / remaining) | Marcel |
| Subtask outside the release's parent set | TIM-230 (parent TIM-49) | Confirm whether it belongs to the Architectural Release | Zain |

## 5. Incomplete work and proposed replanning

| Item | Owner | Status | Remaining | Proposal |
| --- | --- | --- | --- | --- |
| TIM-170 / TIM-189 FA3 structural overview | Rowan | Test | VP diagram update, VPository link, peer review | Finish in Iteration 12; diagram update prepared |
| TIM-168 / TIM-184 FA1 structural overview | Marcel | Design / To Do | FA1 interfaces and diagram | Carry to Iteration 12 or split remaining scope |
| TIM-180, TIM-216–218 Capstone Report | Marcel | To Do | Integrate diagrams, architecture sections, review | Confirm whether superseded by the Elaboration report; close or replan |
| TIM-181, TIM-219, TIM-220 coordination | Rowan | To Do | This audit, plus worklogs from every owner | Close TIM-219 with this audit; close TIM-220 once owners log effort |

Per the tickets' tracking rules, unfinished items stay open with their completed evidence
preserved rather than being marked Done early.

## 6. Risk Management Plan alignment

| Risk | Owner | Status | Relationship to this release |
| --- | --- | --- | --- |
| PRM-21 R-PRJ-07 Architectural design and implementation divergence | Nawaf | Monitoring | Active. Several design diagrams (FA1, FA3) lag the implemented code; model-to-code traceability (`docs/architecture/model-traceability.md`) is the mitigation. Keep monitoring until TIM-168 and TIM-170 are reconciled. |
| PRM-22 R-PROD-T06 Infeasible or incorrect study plan generation | Nawaf | Monitoring | Mitigated by FA2 scheduler tests and the regression suite; no Architectural Release item is open against it. |

The unrecorded effort in §2 also affects schedule-risk monitoring: without actual hours,
velocity cannot be measured for the next release plan.

## 7. Summary for the release record

- Baseline: 19 tasks / 125 story points; 50 subtasks / 196 estimated hours.
- Delivered: 58 of 71 items Done; 11 open (mostly FA1 and FA3 diagrams, the report, and coordination).
- Main gap: actual effort is recorded for only 26 of 69 work items (83.5 hours).
- Next step: each owner logs actual hours on their Done items; then TIM-220 and TIM-181 can close.
