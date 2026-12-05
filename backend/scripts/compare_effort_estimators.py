"""Compare pass-through, baseline and personal effort estimators (TIM-321).

Each synthetic student's tasks are replayed in order. Before each task,
every estimator sees only that student's earlier tasks and suggests
minutes for it; the suggestion is scored against the minutes the task
actually took. This is how the estimator would be used for real: no
peeking at future tasks and no other students' data.

Scoring (only tasks with at least 3 earlier tasks, where estimators can
differ; with less history all three return the student's estimate):
    MAE      mean absolute error in minutes
    MAPE     mean absolute error as a % of the actual minutes
    Model    % of suggestions where the personal model was used

Two datasets are run:
    uncapped  reports can record time over the plan (after TIM-314)
    capped    today's FA2 reports, capped at the planned minutes

Usage (from the backend folder):

    python -m scripts.compare_effort_estimators [output.csv]

No database or network is needed. The default output is
effort_estimator_comparison.csv beside the repo folder.
"""

import csv
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.application.estimation.baseline import (
    MIN_HISTORY,
    RatioBaselineEstimator,
)
from app.application.estimation.pass_through import (
    PassThroughEffortEstimator,
)
from app.application.estimation.personalized import (
    PersonalizedEffortEstimator,
)
from app.domain.estimation.effort import (
    EffortSample,
    EffortTask,
    EstimateSource,
)
from scripts.synthetic_effort_history import generate_students


STUDENTS = 200
SEED = 49635
NOW = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parents[3] / "effort_estimator_comparison.csv"
)

ESTIMATORS = {
    "pass_through": PassThroughEffortEstimator(),
    "baseline": RatioBaselineEstimator(),
    "personal": PersonalizedEffortEstimator(),
}


def as_task(sample: EffortSample) -> EffortTask:
    """The task as it looked before it was done. The deadline is set so
    task_features sees the same lead days the student actually had."""

    return EffortTask(
        task_id=sample.task_id,
        course_id=sample.course_id,
        difficulty=sample.difficulty,
        weight_percent=sample.weight_percent,
        estimated_effort_minutes=sample.estimated_effort_minutes,
        due_at=NOW + timedelta(days=2 * sample.lead_days),
    )


def evaluate(capped: bool) -> dict:
    """Errors per (profile, estimator), plus how often the model won."""

    errors = defaultdict(list)
    model_used = defaultdict(int)

    for habits, tasks in generate_students(STUDENTS, seed=SEED, capped=capped):
        for index in range(MIN_HISTORY, len(tasks)):
            history = tasks[:index]
            target = tasks[index]
            actual = target.completed_minutes
            task = as_task(target)

            for name, estimator in ESTIMATORS.items():
                result = estimator.estimate(task, history, NOW)
                error = abs(result.suggested_minutes - actual)

                for profile in (habits.name, "all"):
                    errors[profile, name].append((error, error / actual))

                    if result.source is EstimateSource.PERSONAL_MODEL:
                        model_used[profile, name] += 1

    return {"errors": errors, "model_used": model_used}


def summary_rows(dataset: str, results: dict) -> list[dict]:
    rows = []
    errors = results["errors"]

    for profile, name in sorted(errors, key=lambda key: (key[0] != "all", key)):
        pairs = errors[profile, name]
        count = len(pairs)

        rows.append({
            "dataset": dataset,
            "profile": profile,
            "estimator": name,
            "predictions": count,
            "mae_minutes": round(sum(e for e, _ in pairs) / count, 1),
            "mape_percent": round(100 * sum(p for _, p in pairs) / count, 1),
            "model_used_percent": round(
                100 * results["model_used"][profile, name] / count, 1
            ),
        })

    return rows


def main() -> None:
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUTPUT
    rows = [
        *summary_rows("uncapped", evaluate(capped=False)),
        *summary_rows("capped", evaluate(capped=True)),
    ]

    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    print(f"{'dataset':<9} {'profile':<18} {'estimator':<13} "
          f"{'MAE':>6} {'MAPE':>6} {'model':>6}")

    for row in rows:
        print(f"{row['dataset']:<9} {row['profile']:<18} "
              f"{row['estimator']:<13} {row['mae_minutes']:>6} "
              f"{row['mape_percent']:>5}% {row['model_used_percent']:>5}%")

    print(f"\nWrote {output}")


if __name__ == "__main__":
    main()
