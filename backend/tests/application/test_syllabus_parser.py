from datetime import date
from decimal import Decimal

from app.application.intake.syllabus_parser import (
    parse_assessment_candidates,
    parse_course_details,
)


SYLLABUS = """
INFO49635 Capstone Project - Fall 2026
Evaluation
Assignment 1 - Due Oct 3 - 10%
Midterm Exam   October 21, 2026   25%
Lab Reports (weekly) 15%
Project Proposal | 2026-11-14 | 20%
Final Exam: 4 Feb 2027 30%
Total 100%
Late penalty: 10% per day
"""

SHERIDAN_OUTLINE = """Effective: Winter 2026
Prerequisites: (MATH37198
AND PROG23672)
INFO47546
Theory of Computation
Total hours: 3.0
Evaluation Plan
In-Class Assignments (8 @ 3.75%)\t30.0%
Tests (4 @ 17.5%)\t70.0%
Total\t100.0%
To pass the course, students must achieve a 50% weighted average across the tests.
"""

COURSE_PLAN = """INFO 49635 – CS Capstone Inception 2026
Evaluation Plan
Assessment Weight Timeline Notes
✓ Project Proposal 10% Week 2
✓ Project Plan 10% Week 3
✓ Project Inception Release 20% Week 7
✓ Project Architectural Release 25% Week 10
✓ Project Elaboration Release 20% Week 13
✓ Project Inception Defence 15% Week 14 Defend the suitability,
✓ Students must earn a minimum of 50% on the project defence.
Week 2
Project Proposal (10%)
Week 13
with Test Plan (20%)
10% per day for up to 3 calendar days after which the assignment cannot be submitted
"""


def titles(text):
    return [c.title for c in parse_assessment_candidates(text, 2026)]


def by_title(text):
    return {c.title: c for c in parse_assessment_candidates(text, 2026)}


def test_finds_assessments_and_ignores_totals_and_penalties():
    assert titles(SYLLABUS) == [
        "Assignment 1",
        "Midterm Exam",
        "Lab Reports weekly",
        "Project Proposal",
        "Final Exam",
    ]


def test_reads_weights_and_date_formats():
    found = by_title(SYLLABUS)

    assert found["Assignment 1"].due_date == date(2026, 10, 3)
    assert found["Midterm Exam"].due_date == date(2026, 10, 21)
    assert found["Project Proposal"].due_date == date(2026, 11, 14)
    assert found["Final Exam"].due_date == date(2027, 2, 4)
    assert found["Final Exam"].weight_percent == Decimal("30")


def test_missing_due_date_is_flagged_not_guessed():
    lab = by_title(SYLLABUS)["Lab Reports weekly"]

    assert lab.due_date is None
    assert lab.issues == ("due date not found",)


def test_table_cells_on_separate_lines():
    text = "Assignment 1\nOct 3\n40%\nMidterm Exam\n2026-10-21\n60%\n"

    found = by_title(text)

    assert found["Assignment 1"].due_date == date(2026, 10, 3)
    assert found["Midterm Exam"].weight_percent == Decimal("60")


def test_empty_text():
    assert parse_assessment_candidates("", 2026) == []


def test_sheridan_outline_splits_repeated_assessments():
    found = parse_assessment_candidates(SHERIDAN_OUTLINE, 2026)

    assert [c.title for c in found] == [
        *(f"In-Class Assignment {n}" for n in range(1, 9)),
        *(f"Test {n}" for n in range(1, 5)),
    ]
    assert sum(c.weight_percent for c in found) == Decimal("100")


def test_sheridan_outline_course_details_skip_prerequisites():
    course = parse_course_details(SHERIDAN_OUTLINE)

    assert (course.code, course.name, course.term) == (
        "INFO47546",
        "Theory of Computation",
        "Winter 2026",
    )


def test_course_plan_uses_only_the_plan_table_with_weeks():
    found = parse_assessment_candidates(COURSE_PLAN, 2026)

    assert [(c.title, c.due_week) for c in found] == [
        ("Project Proposal", 2),
        ("Project Plan", 3),
        ("Project Inception Release", 7),
        ("Project Architectural Release", 10),
        ("Project Elaboration Release", 13),
        ("Project Inception Defence", 14),
    ]
    assert found[0].issues == ("due in week 2, enter the date",)
    assert parse_course_details(COURSE_PLAN).code == "INFO49635"


def test_plan_is_found_by_its_total_not_by_names():
    text = (
        "You should spend about 60% of studio sessions sketching.\n"
        "Sketchbook review 20% Week 3\n"
        "Still life piece 30% Week 6\n"
        "Peer showcase 10% Week 8\n"
        "Gallery night piece 40% Week 13\n"
    )

    assert titles(text) == [
        "Sketchbook review",
        "Still life piece",
        "Peer showcase",
        "Gallery night piece",
    ]


def test_missing_weeks_come_from_the_weekly_schedule():
    text = (
        "Tests (2 @ 25%) 50%\n"
        "Group Project 50%\n"
        "Week 6\n"
        "Test 1 in class\n"
        "Week 12\n"
        "Test 2 and Group Project demo\n"
    )

    found = by_title(text)

    assert found["Test 1"].due_week == 6
    assert found["Test 2"].due_week == 12
    assert found["Group Project"].due_week == 12


def test_labelled_course_details():
    course = parse_course_details(
        "Course Code: PROG24178\nCourse Name: Java Programming\nFall 2026\n"
    )

    assert (course.code, course.name, course.term) == ("PROG24178", "Java Programming", "Fall 2026")


def test_missing_course_details():
    course = parse_course_details("Midterm 25%\n")

    assert (course.code, course.name, course.term) == (None, None, None)