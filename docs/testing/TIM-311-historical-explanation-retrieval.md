# TIM-311 - Historical Study Plan Explanation Retrieval

## Traceability

- Functional area: FA2
- Release: Elaboration Release
- Use case: UC47 - Recover a Saved Study Plan
- Related explainability use cases: UC38 and UC40
- Formal test case: TC-FA2-09 / TWTP-11
- Original validation baseline:
  1d674e26f8b7c39acc9a38a582d985b07a36d18a
- Corrective branch: fix/fa2-elaboration-validation
- Parent corrective commit:
  ee306dcd11582f20f4c37c44d18bc0427c4606bd
- Requirements reconciliation reference: VPository revision 127

## Original Finding

Formal TC-FA2-09 validation demonstrated that saved study-plan
revisions, archived blocks and full generation snapshots were
preserved correctly.

However, the historical detail API and history interface did
not expose the original priority rankings, factor explanations
and task allocations required by the written test case.

Steps 2 and 5 were only partially satisfied. The formal
test case was recorded as Fail and TIM-311 was created.

No historical snapshot loss, scheduling error or unauthorized
access was established during the original execution.

## Requirements Disposition

The existing detailed design limited historical retrieval
to revision metadata and archived study sessions.

The formal test case specified broader historical evidence
retrieval. The selected correction extends the existing
API and user interface while preserving the original test
case acceptance criteria.

This is a localized explainability and traceability
extension, not a scheduling or persistence redesign.

## Backend Correction

Extend HistoricalStudyPlanRevisionResponse through
the existing PersistedStudyPlanResponse contract.

Reuse study_plan_to_response() to serialize the selected
historical revision and its stored generation snapshot.

Additional public fields:

- evaluated_at
- total_scheduled_minutes
- priorities
- allocations
- explanation_available

Existing revision identifiers, generation timestamp,
snapshot_present and archived blocks remain available.

Historical scores and explanations are not recalculated.
Raw result_snapshot objects and internal metadata are not
returned through the public historical response.

Legacy revisions without snapshots retain their archived
blocks and explicitly indicate unavailable explanations.

Existing authentication, student ownership and read-only
repository boundaries are preserved.

## Frontend Correction

Extend the existing StudyPlanHistory component with a
Historical Planning Evidence section.

Display the selected revision's original:

- Evaluation timestamp
- Scheduled and unallocated effort
- Priority rankings and scores
- Factor contributions and explanations
- Task allocation breakdown

Task titles may reflect current academic records; the
interface explicitly discloses this limitation.

Existing progress-reporting and recovery controls remain
in place.

Legacy revisions display an explanation-unavailable message
without fabricating scores or allocation evidence.

No new page, dependencies, database migration or scheduling
algorithm change is included.

## Automated Validation

Red phase:
- Four new API regression scenarios executed.
- Three expected failures reproduced the missing contract.
- Existing security and read-only boundary passed.

Backend green phase:
- 199 tests passed; zero failures or skips.
- All four new historical retrieval scenarios passed.
- All 195 existing tests passed, including the TIM-312
  and TIM-313 corrective regression scenarios.

Frontend validation:
- 40 unit tests passed.
- Nine historical browser tests passed.
- Seven existing browser tests preserved.
- Two new TIM-311 browser scenarios passed.
- Production Vite build succeeded.

The automated browser suite uses mocked HTTP responses
with a temporary local-demo configuration.

## Formal Corrective Retest

VR.10.3E.5 executed all six original TC-FA2-09 procedures
using real React, Chromium, FastAPI and PostgreSQL.

A fresh isolated PostgreSQL cluster was migrated to
e4b8a2c6f1d3.

Results:

1. PASS - Original 180-minute study plan persisted.
2. PASS - Original historical rankings, explanations
   and allocations were visible through the browser.
3. PASS - Task B effort increased from 60 to 90 minutes;
   availability extended by 30 minutes; the same plan
   regenerated to 210 scheduled minutes.
4. PASS - Both revisions retrieved in the correct order.
5. PASS - Both revision-specific API responses and browser
   displays reconciled with immutable PostgreSQL evidence.
6. PASS - Refresh and repeated history retrieval preserved
   both revisions without additional database mutation.

Final persistence inventory:

- One saved study plan
- Two historical revisions
- Seven archived study blocks
- Zero session reports
- Exactly two browser generation requests
- Zero historical retrieval mutations

The original failure evidence remains retained separately.

## Evidence References

External evidence retained under TimeWise-VR10-Corrective:

- TIM-311-Red-119796e07092
- TIM-311-API-Green-14e292d5c5da
- TIM-311-UI-20f5ef13ad52
- TIM-311-Formal-Retest-0d62ba537241

Formal evidence includes API responses, PostgreSQL snapshots,
browser screenshots, request inventories, a native database
archive, an execution report and a SHA-256 evidence manifest.

All 26 manifested formal evidence files were verified.
The five corrective source and test files were checked
against the recorded formal execution hashes before commit.

## Limitations and Remaining Closure

The formal retest uses local-demo authentication and does
not establish production Auth0 or cloud deployment readiness.

The native archive and catalog were verified; a full
database restoration drill was not performed.

The generic invalid-snapshot HTTP error path has not been
independently exercised through a dedicated endpoint test.

Targeted VPository design reconciliation, consolidated
release regression, pull request integration and formal
Jira closure remain pending.

The original TC-FA2-09 failure must remain in its execution
history alongside the successful corrective retest.
