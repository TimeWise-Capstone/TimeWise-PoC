# TimeWise — M3 Deterministic Priority Policy

Status: Provisional — Pending Team Architectural Review

## Purpose

M3 implements deterministic academic task prioritization and
explainable ranking for FA2.

The implementation is derived from the Inception requirements
but introduces a provisional scoring policy not prescribed by
the conceptual domain model.

## Scoring Policy

Policy identifier: m3-provisional-v1

Maximum score: 100 points.

| Factor            | Maximum | Calculation                            |
| ----------------- | ------: | -------------------------------------- |
| Deadline urgency  |      40 | Deadline proximity bands               |
| Assessment weight |      20 | weight_percent / 5                     |
| Remaining effort  |      15 | min(remaining_minutes, 600) / 40       |
| Difficulty        |      10 | difficulty \* 2                        |
| Capacity pressure |      15 | Available time versus remaining effort |

### Deadline Bands

- Overdue or due now: 40 points
- Within 24 hours: 35 points
- Within 3 days: 28 points
- Within 7 days: 18 points
- More than 7 days away: 6 points

### Capacity Pressure

- Remaining effort exceeds available time: 15 points
- Remaining effort equals available time: 10 points
- Available time is less than twice remaining effort: 5 points
- Otherwise: 0 points

Completed tasks receive zero priority and are excluded from
active rankings.

## Ranking Rules

1. Higher total priority score first.
2. Earlier deadline first.
3. Smaller UUID first.

All active tasks must share the same evaluation instant.

## Capacity Integration

Effective study capacity is calculated from student-defined
availability minus confirmed commitments.

For each task, usable free time is restricted to the period
between the evaluation instant and the task deadline.

These calculations do not reserve time across multiple tasks.

## Explainability

The scoring engine returns individual factor contributions
with human-readable reasons.

The total score is calculated from those contributions.

## Current Limitations

- Priority is not proof of scheduling feasibility.
- Individual capacity may be counted for multiple competing tasks.
- The scoring policy has not yet been empirically calibrated.
- The current service does not verify authenticated student ownership.
- The priority policy version is not yet embedded in results.
- Task allocation and responsible recovery are not implemented.
- Persistence and frontend integration are not implemented.

## Architectural Decisions Requiring Review

- Approve or revise factor weights and urgency bands.
- Define handling of overdue tasks and recovery actions.
- Define multi-task assessment weight allocation.
- Establish prioritization fairness and evaluation criteria.
- Define scheduling feasibility and capacity reservation.
- Determine future ML effort-adjustment integration boundaries.

## Traceability

Relevant Inception requirements:

- BR002: Blocked Period Protection
- BR003: Academic Deadline Protection
- BR004: Explainable Priority Decisions
- BR005: Student Schedule Control
- BR006: Responsible Recovery

M3 primarily establishes the foundation for BR004 and
uses the time constraints developed in M2.

The remaining rules require additional implementation.

## Verification

At the M3 integration checkpoint:

- 153 automated tests passed.
- One non-blocking Starlette/httpx deprecation warning.
- Domain and application integration tested with synthetic data.
- No production end-to-end deployment claim.
