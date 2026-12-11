# FA4 Effort Estimator Contract (F-09)

**Owner:** Zain (FA4). **Consumer:** Nawaf (FA2).
**Jira:** TIM-315 (story), TIM-316 to TIM-321. Known data limitation: TIM-314.

This is the contract FA2 uses to show a suggested effort estimate beside the student's own estimate. The response format is fixed. The model behind it can be retrained or replaced without changing anything on the FA2 side.

## Endpoint

```
GET /api/v1/effort-estimates/tasks/{task_id}
Authorization: Bearer <token>
```

- Read-only. Nothing is saved and the task is not changed.
- `404` if the task is missing or belongs to another student. `401` without a valid token.

## Response

```json
{
  "task_id": "4f1c...",
  "student_estimate_minutes": 120,
  "suggested_minutes": 90,
  "has_enough_history": true,
  "source": "baseline",
  "history_size": 6,
  "reason": "Based on your last 6 tasks, you usually spend about 75% of the time you plan."
}
```

| Field | Meaning |
|---|---|
| `student_estimate_minutes` | The task's `estimated_effort_minutes`, as the student entered it. |
| `suggested_minutes` | The suggestion, rounded to 5 minutes. Equals the student's estimate when there isn't enough history. |
| `has_enough_history` | `false` means cold start. Show the student's estimate only, or label the suggestion as their own. |
| `source` | `student_estimate` (cold start), `baseline` (personal ratio) or `personal_model` (ridge model). |
| `history_size` | How many past tasks were used. |
| `reason` | A short sentence that can be shown to the student as is. |

## How FA2 should use it

- Show `suggested_minutes` as a suggestion beside the student's estimate, never as a silent replacement. The student decides.
- Show `reason` and the agreed note that the estimate is machine-made and may be wrong.
- Nothing needs to be cached. The call is cheap: one query plus a fit over tens of rows at most.

## How the suggestion is made

1. **Only this student's data.** Their session reports are joined to their plan revision blocks and tasks. The task being estimated is left out of its own history. No data from other students is ever used.
2. **One sample per past task.** Planned and completed minutes are summed over the task's reported sessions. Missed sessions are skipped, because a skipped block says the student didn't study, not how long the task takes.
3. **Fewer than 3 past tasks:** the student's own estimate (`student_estimate`).
4. **3 to 7 past tasks:** the baseline. The average actual/planned ratio is blended with 3 imaginary tasks that went exactly as planned, so a few odd tasks can't swing it. It is limited to between 0.5x and 2.0x (`baseline`).
5. **8 or more past tasks:** a small ridge regression on that student's history. Features are difficulty, weight, estimated minutes (log) and days before the deadline. It is used only if it beats the baseline on the student's own history by at least 2% (leave-one-out). Otherwise the baseline answers, so the model can never do worse than the simple ratio (`personal_model` or `baseline`).

## Known limitation (TIM-314)

FA2 session reports can't record more minutes than the block planned. Until that is fixed (planned for January 2027), the estimator can learn that a student finishes early but not that they run over, so suggestions can be lower than the student's estimate but rarely higher. Once reports can record overtime, the estimator uses it automatically. The pipeline and this contract don't change.

## Code

| Layer | Location (`backend/app/`) |
|---|---|
| Domain models | `domain/estimation/effort.py`, `domain/estimation/history.py` |
| Ports | `application/ports/effort_estimator.py`, `application/ports/effort_history_reader.py` |
| Estimators | `application/estimation/pass_through.py`, `baseline.py`, `ridge.py`, `personalized.py` |
| Use case | `application/estimation/estimate_effort.py` |
| Database reader | `infrastructure/repositories/effort_history_reader.py` |
| Endpoint | `api/v1/effort_estimates.py`, `api/v1/effort_estimate_schemas.py` |
