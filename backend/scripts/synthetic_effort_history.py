"""Synthetic per-student effort histories for evaluating the estimator.

There is no real student history yet, so this generates students with
hidden habits and checks whether the estimators recover them. Each
student is generated on their own: no student's data depends on another's.

Habits (all hidden from the estimators):
    base_ratio       how much of the planned time they usually need
    difficulty_slope how much harder tasks change that (log ratio per level)
    lead_slope       how studying closer to the deadline changes it
    noise            day-to-day randomness (log scale)

capped=True mimics today's FA2 reports, which can't record more minutes
than planned (TIM-314).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from app.domain.estimation.effort import EffortSample


@dataclass(frozen=True, slots=True)
class StudentHabits:
    name: str
    base_ratio: float
    difficulty_slope: float
    lead_slope: float
    noise: float

    def true_ratio(self, difficulty: int, lead_days: float) -> float:
        """Expected actual/planned ratio, before noise."""

        return math.exp(
            math.log(self.base_ratio)
            + self.difficulty_slope * (difficulty - 3)
            + self.lead_slope * (lead_days - 3) / 3
        )


PROFILES = ("steady", "difficulty_driven", "deadline_driven", "noisy")


def random_habits(rng: random.Random, profile: str) -> StudentHabits:
    base = math.exp(rng.uniform(math.log(0.6), math.log(1.5)))

    if profile == "steady":
        return StudentHabits(profile, base, 0.0, 0.0, 0.08)

    if profile == "difficulty_driven":
        return StudentHabits(profile, base, rng.uniform(0.08, 0.2), 0.0, 0.1)

    if profile == "deadline_driven":
        # Studying early (more lead days) takes less time.
        return StudentHabits(profile, base, 0.0, rng.uniform(-0.25, -0.1), 0.1)

    if profile == "noisy":
        return StudentHabits(profile, base, 0.0, 0.0, 0.35)

    raise ValueError(f"Unknown profile: {profile}")


def generate_tasks(
    habits: StudentHabits,
    count: int,
    rng: random.Random,
    capped: bool = False,
    first_task_number: int = 1,
) -> list[EffortSample]:
    samples = []

    for offset in range(count):
        difficulty = rng.randint(1, 5)
        lead_days = rng.uniform(0.0, 8.0)
        estimate = 5 * rng.randint(6, 60)
        ratio = habits.true_ratio(difficulty, lead_days) * math.exp(
            rng.gauss(0.0, habits.noise)
        )
        completed = max(1, round(estimate * ratio))

        if capped:
            completed = min(completed, estimate)

        samples.append(
            EffortSample(
                task_id=UUID(int=first_task_number + offset),
                course_id=UUID(int=rng.randint(1, 4)),
                difficulty=difficulty,
                weight_percent=Decimal(rng.randint(5, 40)),
                estimated_effort_minutes=estimate,
                planned_minutes=estimate,
                completed_minutes=completed,
                lead_days=lead_days,
            )
        )

    return samples


def generate_students(
    count: int,
    tasks_per_student: tuple[int, int] = (4, 30),
    seed: int = 49635,
    capped: bool = False,
) -> list[tuple[StudentHabits, list[EffortSample]]]:
    """Students cycle through PROFILES so every habit type is covered."""

    rng = random.Random(seed)
    students = []

    for number in range(count):
        habits = random_habits(rng, PROFILES[number % len(PROFILES)])
        tasks = rng.randint(*tasks_per_student)

        students.append(
            (habits, generate_tasks(habits, tasks, rng, capped))
        )

    return students
