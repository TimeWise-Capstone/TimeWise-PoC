# TIM-312 - Reject Premature Study-Session Progress Reports

## Traceability

- Functional area: FA2
- Release: Elaboration Release
- Use case: UC47 - Recover a Saved Study Plan
- Formal test case: TC-FA2-10 / TWTP-12
- Corrective branch: fix/fa2-elaboration-validation
- Baseline: 5964cf550beec659a7e9b617f048e2134f32e5e7
- Original validation date: 2026-12-04
- Corrective validation date: 2026-12-06 (America/Toronto)

## Defect

The original formal validation returned HTTP 200 and persisted
a study-session report for a scheduled block that had not ended.

The expected behaviour was HTTP 422 without persistence.

## Root Cause

The session-report repository validated ownership, outcome,
completed effort and historical block identity, but did not
validate temporal eligibility before inserting a new report.

## Correction

Before inserting a new report, the repository verifies that:

1. The canonical historical study block has ended.
2. The report timestamp does not precede the block end.
3. The report timestamp does not exceed trusted server time.

Timestamps are normalized to UTC. The trusted server timestamp
is reused for the recorded_at field.

The existing API controller maps validation errors to HTTP 422.

Existing report retrieval, exact retries, conflict handling,
ownership checks and transaction locks remain unchanged.

No database migration or frontend production change is included.

## Automated Validation

Red phase:
- Seven targeted temporal scenarios.
- Four expected failures and three passes.
- Invalid requests returned HTTP 200 and persisted reports.

Green phase:
- 189 tests passed; zero failures or skips.
- All seven temporal scenarios passed.
- All 182 existing tests in the selected regression passed.

## Formal PostgreSQL Retest

All seven TC-FA2-10 procedures were exercised at the API and
database levels, with 18 successful verification checks.

The original four negative submission scenarios and three
additional timestamp-hardening scenarios were rejected.

Final persistence checks confirmed:
- Seven independent synthetic students.
- Exactly three valid reports and no invalid reports.
- Seven preserved historical revisions.
- All seven academic tasks retained 180 minutes remaining effort.
- Exact retries and conflicts caused no additional writes.

Migration head: e4b8a2c6f1d3.

The independent disposable PostgreSQL instance was stopped
after evidence collection. Existing validation and development
database containers were not stopped or targeted.

## Evidence References

External evidence retained under TimeWise-VR10-Corrective:

- TIM-312-Red-f6b618dd663d
- TIM-312-Green-bf13ff83c41e
- TIM-312-Formal-Retest-4cd08f9fb769

The formal evidence includes JSON database snapshots,
execution results, SHA-256 manifest and a native database archive.

## Limitations

The corrective formal retest exercised the real API and
PostgreSQL persistence rather than repeating every browser
procedure from the original formal execution.

Strict server-time validation does not provide a future
clock-skew allowance.

Existing historical reports are not rewritten or deleted.
The original invalid report remains preserved as defect evidence.

Final consolidated regression and release integration remain
subject to the remaining corrective development checkpoints.
