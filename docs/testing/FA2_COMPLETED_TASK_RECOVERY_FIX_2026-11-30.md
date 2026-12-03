# TimeWise - FA2 Completed-Task Recovery Correction

**Defect reference:** FA2-FIX-01

**Functional area:** FA2 - Scheduling and Adaptive Recovery

**Date:** November 30, 2026

**Status:** Technical correction and regression validation
complete. Team review and develop integration remain pending
at the time of this record.

## 1. Defect description

During defence preparation, a realistic student walkthrough
identified an adaptive recovery edge case.

The student completed an academic task, retained its record
with zero remaining effort and generated a fresh study plan.

Ordinary generation correctly excluded the completed task.
However, recovery rejected the latest historical revision
because the complete set of current academic task identifiers
did not match the historical generation allocations.

The reported recovery review reason was:

`current_tasks_differ_from_historical_generation`

The original issue was observed during the Revision 7
student walkthrough.

## 2. Root cause

Three related implementation assumptions required correction:

- Recovery orchestration required exact equality between
  current academic task IDs and historical generation task IDs.
- Domain effort reconciliation imposed the same equality rule.
- Recovery allocation assumed that every current academic
  task had a corresponding reconciliation balance.

Completed academic records remain stored in PostgreSQL even
when ordinary scheduling correctly excludes them.

The failure was conservative: recovery stopped rather than
persisting an inconsistent replacement plan. Nevertheless,
the rejection incorrectly prevented legitimate recovery.

## 3. Targeted correction

The corrected policy distinguishes completed non-generation
tasks from historical generation tasks.

| Task condition | Recovery behaviour |
| --- | --- |
| Historical unfinished task | Reconcile normally |
| Completed task outside generation | Exclude from recovery calculation |
| Completed task inside generation | Retain for historical reconciliation |
| Unfinished task outside generation | Require review |
| Missing historical task | Require review |
| Duplicate current task identity | Reject inconsistent evidence |

All historical tasks must still exist in current academic
records. Additional tasks are ignored for reconciliation
only when they are completed.

The complete authoritative academic input set remains
available for proposal fingerprinting and freshness checks.

The correction changes only three production files:

- `backend/app/application/planning/recovery_orchestration.py`
- `backend/app/application/planning/recovery_workflow.py`
- `backend/app/domain/planning/recovery_effort.py`

No scheduling priority formula, API contract, database
schema, frontend implementation or acceptance coordinator
redesign was required.

## 4. Test-driven correction evidence

### RED phase - FA2-FIX-01.2

Permanent regression tests were introduced before correcting
the production implementation.

Results:

- 48 existing and safety cases passed.
- Five new defect-reproduction cases failed as expected.
- No unexpected failures, errors or skips.

The five expected failures reproduced both the orchestration
rejection and the domain reconciliation exception.

### GREEN phase - FA2-FIX-01.3

After applying the three-file correction:

- All 53 orchestration and effort-reconciliation cases passed.
- All 349 related recovery regression cases passed.
- Total checkpoint passes: 402.
- Unexpected failures: zero.

All five previously failing reproduction cases passed.

### PostgreSQL acceptance - FA2-FIX-01.4

Eleven real PostgreSQL recovery cases passed, including the
new completed-task acceptance scenario.

The existing acceptance persistence suite also passed all
32 cases.

The new scenario verified:

- Ordinary generation excludes completed academic records.
- Recovery preview succeeds with a completed extra record.
- Changing completed-task metadata invalidates a signed proposal.
- Stale acceptance returns HTTP 409 without additional writes.
- Reopening a completed extra task requires student review.
- Restoring completion permits a fresh signed proposal.
- Explicit acceptance commits the correct plan and effort.
- The excluded completed record remains unchanged.
- Exact retry preserves the original accepted revision.
- Repeated recovery does not deduct progress twice.

Remaining effort changed from 180 to 150 to 130 minutes
across two accepted recovery cycles.

The completed extra academic record remained at zero
remaining minutes throughout both cycles.

Existing concurrency, rollback, ownership, historical
revision and retained-session lineage checks also passed.

## 5. Final consolidated regression - FA2-FIX-01.5A

Executed on November 30, 2026.

The application baseline was integrated develop commit:

`fdc589a39032139a0e30381e43f2a9ae9aaeb52c`

The regression was executed with the six validated pending
source and test changes belonging to this defect correction.

| Suite | Passed |
| --- | ---: |
| Standard backend regression | 1086 |
| Isolated PostgreSQL recovery and locking | 14 |
| Frontend API client | 28 |
| Non-live Chromium browser regression | 80 |
| Total | 1208 |

Failures across executed suites: zero.

Frontend production build: PASS.

Regression elapsed time: 143.43 seconds.

Nine additional standard backend cases and one additional
PostgreSQL case were introduced by this correction.

The earlier M9.6 regression recorded 1198 passing cases.
The November 30 result supersedes that count for this
corrected source baseline without altering historical evidence.

Of 29 standard backend skips, 14 were executed successfully
in the separate isolated PostgreSQL run.

Fifteen other opt-in backend cases and two legacy live
browser cases were outside this final regression inventory.

The known TestClient dependency deprecation warning and
offline navigation proxy warnings remain nonblocking.

All 15 isolated database table counts and migration revision
`d9e63f2a718b` were preserved during final regression.

No development database connections, migrations or container
restarts occurred during the final regression checkpoint.

## 6. Live student walkthrough - FA2-FIX-01.5B

The developer returned to the existing student recovery
scenario and reported a successful partial recovery preview
on November 30, 2026, at 01:30 local time.

The previous task-set mismatch rejection was absent.

The reported preview contained:

| Academic task | Remaining minutes | Protected minutes |
| --- | ---: | ---: |
| SQL Assignment | 180 | 180 |
| Theory Final Exam | 360 | 360 |
| Cloud Architecture Project | 240 | 240 |
| Database Final Exam | 300 | 300 |
| Cloud Computing Quiz | 60 | 0 |
| Total | 1140 | 1080 |

Eighteen existing study sessions were protected.

The remaining 60 minutes of quiz preparation could not
fit within the applicable scheduling capacity.

The previously completed academic task did not appear in
the recovery balances or proposed allocations.

This was a read-only live preview. No new proposed blocks
were present and no live acceptance was performed.

The UI also indicated that an acceptance token was unavailable.
The exact reason was not independently established during this
walkthrough. This does not negate the successful calculation
or the separate real PostgreSQL acceptance evidence.

Live preview verification is based on the reported application
result. The original revision identity and unchanged completed
record were not independently inspected through a database query
during this final walkthrough.

## 7. Scope and safety

This correction does not weaken historical task reconciliation,
student ownership, signed proposal freshness, transaction
locking or explicit acceptance requirements.

Completed non-generation tasks remain persisted academic
records. They are excluded only from the relevant recovery
calculation.

No additional production feature, database migration,
frontend change or scheduling algorithm redesign is included.

The live preview was not forced into a ready outcome.
Legitimate partial and review-required results remain valid.

## 8. Integration and closure

The correction is developed on:

`fix/fa2-completed-task-recovery`

The intended pull request target is `develop`.

Technical validation does not establish formal team approval,
independent-user acceptance or production deployment.

The earlier M9 technical completion evidence remains available
in the repository's architecture documentation:

[FA2 M9 Technical Completion Record](../architecture/FA2_M9_COMPLETION_2026-11-25.md)
