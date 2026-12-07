# TIM-313 - Protect Recovery Acceptance Validation Responses

## Traceability

- Functional area: FA2
- Release: Elaboration Release
- Use case: UC47 - Recover a Saved Study Plan
- Formal test case: TC-FA2-16 / TWTP-18
- Corrective branch: fix/fa2-elaboration-validation
- Parent corrective commit: c24a64d1ceeaba0ecab1ed2e98ab98c909c778c5
- Original validation date: 2026-12-04
- Corrective validation date: 2026-12-06 (America/Toronto)

## Defect

During formal recovery rejection testing, a request containing
a valid signed recovery proposal reference but omitting the
required confirmation field returned HTTP 422.

The request was rejected without persistence, but the default
validation response reflected the submitted proposal token.

No unauthorized recovery, signing-key compromise or
cross-student disclosure was established.

## Root Cause

FastAPI request validation occurs before execution of the
recovery acceptance endpoint.

The default request-validation response can include submitted
input values and field locations containing sensitive data.

Existing endpoint-level exception handling could not protect
these earlier validation responses.

## Correction

Introduce a dedicated RecoveryAcceptanceRoute derived from
FastAPI APIRoute and register only recovery acceptance through
the protected child router.

Intercept RequestValidationError and return HTTP 422 with
Cache-Control: no-store.

Map recognized validation failures to predefined safe messages
for confirmation, proposal token and revision identifier fields.

Unexpected fields and other validation failures receive fixed
generic messages.

Do not serialize submitted values, arbitrary field names,
raw exception messages or validation context.

Preserve the existing request schema, authentication,
ownership checks, token verification, acceptance coordinator,
transaction boundaries and successful response contract.

No global validation-handler redesign, database migration,
frontend change or signing algorithm change is included.

## Automated Validation

Red phase:
- Six security scenarios executed.
- Five expected failures caused by token disclosure.
- Existing explicit false-confirmation handling passed.

Initial green phase:
- 342 tests passed; zero failures or skips.
- All six security scenarios passed.

Final refinement:
- Preserve safe field-level validation feedback.
- Strengthen tests to assert the exact safe response messages.
- 342 tests passed; zero failures or skips.
- All six new scenarios and 336 existing tests passed.
- All 82 application-wide security boundary tests passed.

The six security scenarios cover omitted confirmation,
token-valued confirmation, unexpected nested values,
unexpected field names, invalid token types and explicit
false confirmation.

Each scenario verifies HTTP 422, no token reflection,
no-store caching policy and unchanged persistence.

## Evidence References

External evidence retained under TimeWise-VR10-Corrective:

- TIM-313-Red-19e20b5dedd0
- TIM-313-Green-1b67d25336cc
- TIM-313-Final-Resume-a4b165e4b504

JUnit results and console logs are retained externally.
Only synthetic proposal tokens were used for these tests.

## Limitations

The original TC-FA2-16 result remains Pass because its
original functional rejection and persistence criteria passed.

The corrective automated regression uses isolated SQLite
fixtures with actual FastAPI request processing.

PostgreSQL-specific confirmation of the corrected HTTP
validation behaviour remains planned for consolidated
corrective regression.

The correction addresses sensitive response reflection
and caching controls. It is not a comprehensive audit of
infrastructure logging or every application endpoint.

Final release integration and Jira closure remain pending.
