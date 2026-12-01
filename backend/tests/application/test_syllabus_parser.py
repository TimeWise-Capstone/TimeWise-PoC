"""Unit tests for finding assessments in syllabus text."""

from datetime import date
from decimal import Decimal

from app.application.intake.syllabus_parser import parse_assessment_candidates


SYLLABUS = """
INFO49635 Capstone Project - Fall 2026
Evaluation
Assignment 1 - Due Oct 3 - 10%
Midterm Exam   October 21, 2026   25%
Lab Reports (weekly) 15%
Project Proposal | 2026-11-14 | 20.5%
Final Exam: 4 Dec 30%
Total 100%
Late penalty: 10% per day
"""


def by_title(candidates):
    return {c.title: c for c in candidates}


def test_finds_each_weighted_assessment():
    found = by_title(parse_assessment_candidates(SYLLABUS, 2026))

    assert set(found) == {
        "Assignment 1",
        "Midterm Exam",
        "Lab Reports weekly",
        "Project Proposal",
        "Final Exam",
    }


def test_reads_weights_and_different_date_formats():
    found = by_title(parse_assessment_candidates(SYLLABUS, 2026))

    assert found["Assignment 1"].due_date == date(2026, 10, 3)
    assert found["Assignment 1"].weight_percent == Decimal("10")
    assert found["Midterm Exam"].due_date == date(2026, 10, 21)
    assert found["Project Proposal"].due_date == date(2026, 11, 14)
    assert found["Project Proposal"].weight_percent == Decimal("20.5")
    assert found["Final Exam"].due_date == date(2026, 12, 4)


def test_missing_due_date_is_flagged_not_guessed():
    lab = by_title(parse_assessment_candidates(SYLLABUS, 2026))["Lab Reports weekly"]

    assert lab.due_date is None
    assert lab.issues == ("due date not found",)


def test_ignores_totals_penalties_and_lines_without_weight():
    titles = [c.title for c in parse_assessment_candidates(SYLLABUS, 2026)]

    assert not any("Total" in t or "penalty" in t.lower() for t in titles)
    assert "Evaluation" not in titles


def test_ignores_impossible_weights_and_duplicates():
    text = "Quiz 1 150%\nQuiz 2 Nov 5 5%\nQuiz 2 Nov 5 5%\n"

    found = parse_assessment_candidates(text, 2026)

    assert [c.title for c in found] == ["Quiz 2"]


def test_reads_tables_split_one_cell_per_line():
    text = (
        "Assessment\nDue\nWeight\n"
        "Assignment 1\nOct 3\n10%\n"
        "Midterm Exam\n2026-10-21\n25%\n"
    )

    found = by_title(parse_assessment_candidates(text, 2026))

    assert set(found) == {"Assignment 1", "Midterm Exam"}
    assert found["Assignment 1"].due_date == date(2026, 10, 3)
    assert found["Midterm Exam"].weight_percent == Decimal("25")


def test_empty_text_gives_no_candidates():
    assert parse_assessment_candidates("", 2026) == []

def test_day_month_year_is_not_read_as_month_day():
    text = "Final Exam: 4 Feb 2027 30%\nAssignment 2 Oct 3 10%\n"

    found = by_title(parse_assessment_candidates(text, 2026))

    assert found["Final Exam"].due_date == date(2027, 2, 4)
    assert found["Assignment 2"].due_date == date(2026, 10, 3)