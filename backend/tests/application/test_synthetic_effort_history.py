import random
import statistics

import pytest

from scripts.synthetic_effort_history import (
    PROFILES,
    StudentHabits,
    generate_students,
    generate_tasks,
    random_habits,
)


def test_same_seed_gives_the_same_students():
    first = generate_students(8, seed=1)
    second = generate_students(8, seed=1)

    assert first == second


def test_every_profile_is_covered():
    students = generate_students(len(PROFILES) * 2)

    assert {habits.name for habits, _ in students} == set(PROFILES)


def test_task_counts_stay_in_range():
    students = generate_students(20, tasks_per_student=(5, 9))

    assert all(5 <= len(tasks) <= 9 for _, tasks in students)


def test_capped_history_never_goes_over_planned():
    students = generate_students(20, capped=True)

    assert all(
        sample.completed_minutes <= sample.planned_minutes
        for _, tasks in students
        for sample in tasks
    )


def test_uncapped_history_can_go_over_planned():
    habits = StudentHabits("slow", 1.4, 0.0, 0.0, 0.05)
    tasks = generate_tasks(habits, 30, random.Random(3))

    assert statistics.mean(sample.ratio for sample in tasks) == pytest.approx(
        1.4,
        rel=0.05,
    )


def test_difficulty_driven_students_take_longer_on_hard_tasks():
    habits = StudentHabits("difficulty_driven", 0.8, 0.2, 0.0, 0.0)

    assert habits.true_ratio(5, 3) > habits.true_ratio(1, 3)


def test_unknown_profile_is_rejected():
    with pytest.raises(ValueError):
        random_habits(random.Random(0), "lazy")
