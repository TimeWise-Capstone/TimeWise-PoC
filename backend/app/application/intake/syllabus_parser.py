"""Find candidate assessments in syllabus text (FA1 document intake).

The parser only makes suggestions. Nothing is saved: the student
reviews every candidate and saves it as a draft assessment.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation


MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

_MONTH_NAME = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?"
    r"|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
)

# "25%" or "25.5 %"
_WEIGHT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")

# 2026-12-04
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")

# Dec 4, December 4 2026, Dec. 4th, 2026
_MONTH_DAY = re.compile(
    _MONTH_NAME + r"\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?",
    re.IGNORECASE,
)

# 4 Dec, 4 December 2026
_DAY_MONTH = re.compile(
    r"\b(\d{1,2})(?!\d)(?:st|nd|rd|th)?\s+" + _MONTH_NAME + r"(?:,?\s+(\d{4}))?",
    re.IGNORECASE,
)

_SKIP_WORDS = ("total", "grade scale", "late penalty", "deduct")

_WEEKDAYS = re.compile(
    r"\b(mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)(day|nesday|sday|urday)?\b\.?",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class AssessmentCandidate:
    """A possible assessment found in the document."""

    title: str
    weight_percent: Decimal | None
    due_date: date | None
    issues: tuple[str, ...]


def _month_number(name: str) -> int:
    # the first three letters are enough: "September" -> "sep"
    return MONTHS[name.lower()[:3]]


def _find_date(line: str, default_year: int) -> tuple[date | None, str]:
    """Return the first date in the line and the line without it."""

    for pattern, kind in (
        (_ISO_DATE, "iso"),
        (_MONTH_DAY, "month_day"),
        (_DAY_MONTH, "day_month"),
    ):
        match = pattern.search(line)
        if match is None:
            continue

        try:
            if kind == "iso":
                year, month, day = (int(g) for g in match.groups())
            elif kind == "month_day":
                month = _month_number(match.group(1))
                day = int(match.group(2))
                year = int(match.group(3)) if match.group(3) else default_year
            else:
                day = int(match.group(1))
                month = _month_number(match.group(2))
                year = int(match.group(3)) if match.group(3) else default_year

            found = date(year, month, day)
        except (ValueError, KeyError):
            continue

        remaining = line[: match.start()] + " " + line[match.end():]
        return found, remaining

    return None, line


def _clean_title(text: str) -> str:
    text = _WEEKDAYS.sub(" ", text)
    text = re.sub(r"\b(due|on|by|weight|worth|of final grade|of grade)\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"[\t|•·:;,\-–—()\[\]]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_assessment_candidates(
    text: str,
    default_year: int,
) -> list[AssessmentCandidate]:
    """Find lines that look like graded assessments.

    A line counts when it has a percentage weight. Due dates are
    optional; anything missing is reported in ``issues`` so the
    student knows what to fill in.
    """

    candidates: list[AssessmentCandidate] = []
    seen_titles: set[str] = set()

    # PDF tables are often read one cell per line, e.g.
    # "Assignment 1" / "Oct 3" / "10%". Keep the last couple of
    # lines so a weight on its own line can use them.
    recent: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or any(word in line.lower() for word in _SKIP_WORDS):
            recent.clear()
            continue

        weight_match = _WEIGHT.search(line)
        if weight_match is None:
            recent = (recent + [line])[-2:]
            continue

        try:
            weight = Decimal(weight_match.group(1))
        except InvalidOperation:
            recent.clear()
            continue

        if not Decimal("0") < weight <= Decimal("100"):
            recent.clear()
            continue

        without_weight = line[: weight_match.start()] + " " + line[weight_match.end():]
        due_date, without_date = _find_date(without_weight, default_year)
        title = _clean_title(without_date)

        if not re.search(r"[a-zA-Z]{2}", title) and recent:
            # weight was alone on its line: use the lines before it
            context = " ".join(recent)
            context_date, context_rest = _find_date(context, default_year)
            due_date = due_date or context_date
            title = _clean_title(context_rest)

        recent.clear()

        if len(title) < 2 or not re.search(r"[a-zA-Z]", title):
            continue

        title = title[:200]
        key = title.lower()
        if key in seen_titles:
            continue
        seen_titles.add(key)

        issues = []
        if due_date is None:
            issues.append("due date not found")

        candidates.append(
            AssessmentCandidate(
                title=title,
                weight_percent=weight,
                due_date=due_date,
                issues=tuple(issues),
            )
        )

    return candidates