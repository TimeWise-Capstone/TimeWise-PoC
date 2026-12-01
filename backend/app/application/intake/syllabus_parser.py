import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


MONTHS = {
    name: number
    for number, name in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
        start=1,
    )
}
MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"

WEIGHT = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*%")
REPEAT = re.compile(r"(\d{1,2})\s*[x×@]\s*(\d{1,3}(?:\.\d+)?)\s*%", re.IGNORECASE)
WEEK = re.compile(r"\bweek\s*(\d{1,2})\b", re.IGNORECASE)
RULE = re.compile(
    r"\b(total|pass|passing|minimum|at least|must|late|per day|penalty|penalties"
    r"|deduct\w*|attendance|hours?|time|overall)\b",
    re.IGNORECASE,
)
GRADE_ROW = re.compile(r"^[A-F][+-]?\s+\d")
DATES = [
    (re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"), "ymd"),
    (re.compile(MONTH + r"\s+(\d{1,2})(?!\d)(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?", re.IGNORECASE), "mdy"),
    (re.compile(r"\b(\d{1,2})(?!\d)(?:st|nd|rd|th)?\s+" + MONTH + r"(?:,?\s+(\d{4}))?", re.IGNORECASE), "dmy"),
]
CODE = re.compile(r"^(?:course\s*code\s*:?\s*)?([A-Z]{3,4})\s?(\d{4,5})\b", re.IGNORECASE)
NAME = re.compile(r"^course\s*(?:name|title)\s*:?\s*(.*)$", re.IGNORECASE)
TERM = re.compile(r"\b(fall|winter|summer|spring)\s+(\d{4})\b", re.IGNORECASE)


@dataclass(frozen=True)
class AssessmentCandidate:
    title: str
    weight_percent: Decimal
    due_date: date | None
    due_week: int | None
    issues: tuple[str, ...]


@dataclass(frozen=True)
class CourseDetails:
    code: str | None
    name: str | None
    term: str | None


@dataclass(frozen=True)
class SyllabusExtraction:
    course: CourseDetails
    candidates: list[AssessmentCandidate]


def find_date(text, year):
    for pattern, kind in DATES:
        for match in pattern.finditer(text):
            groups = match.groups()
            try:
                if kind == "ymd":
                    found = date(int(groups[0]), int(groups[1]), int(groups[2]))
                elif kind == "mdy":
                    found = date(int(groups[2] or year), MONTHS[groups[0][:3].lower()], int(groups[1]))
                else:
                    found = date(int(groups[2] or year), MONTHS[groups[1][:3].lower()], int(groups[0]))
            except ValueError:
                continue
            return found, text[: match.start()] + " " + text[match.end():]
    return None, text


def clean_title(text):
    text = WEEK.sub(" ", text)
    text = re.sub(r"\b(due|weight|worth)\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\s[-–—]+\s|[\t|•:;,()\[\]]", " ", " " + text + " ")
    text = re.sub(r"^\W+", "", text.strip())
    return re.sub(r"\s+", " ", text).strip(" -–—")


def singular(title):
    if title.lower().endswith("zzes"):
        return title[:-3]
    if title.lower().endswith("ies"):
        return title[:-3] + "y"
    if title.lower().endswith("s") and not title.lower().endswith("ss"):
        return title[:-1]
    return title


def weighted_rows(lines, year):
    rows = []
    for index, line in enumerate(lines):
        clean = REPEAT.sub(" ", line)
        weights = list(WEIGHT.finditer(clean))
        if not weights or RULE.search(line) or GRADE_ROW.match(line):
            continue

        weight = Decimal(weights[-1].group(1))
        if not 0 < weight <= 100:
            continue

        rest = WEIGHT.sub(" ", clean)
        due, _ = find_date(rest, year)
        week = WEEK.search(rest)
        title = clean_title(find_date(WEIGHT.sub(" ", clean[: weights[-1].start()]), year)[1])

        if not re.search(r"[A-Za-z]{2}", title):
            context = " ".join(l for l in lines[max(0, index - 2):index] if not WEIGHT.search(l))
            due = due or find_date(context, year)[0]
            week = week or WEEK.search(context)
            title = clean_title(find_date(context, year)[1])

        if re.search(r"[A-Za-z]{2}", title):
            repeat = REPEAT.search(line)
            rows.append((index, title[:200], weight, due, int(week.group(1)) if week else None, repeat))
    return rows


def plan_rows(rows):
    for start in range(len(rows)):
        total = Decimal(0)
        for end in range(start, len(rows)):
            if end > start and rows[end][0] - rows[end - 1][0] > 6:
                break
            total += rows[end][2]
            if end > start and abs(total - 100) <= Decimal("0.5"):
                return rows[start : end + 1]
            if total > Decimal("100.5"):
                break
    return rows


def schedule_week(title, lines):
    week = None
    for line in lines:
        heading = re.match(r"week\s*(\d{1,2})\b", line, re.IGNORECASE)
        if heading:
            week = int(heading.group(1))
        if week and re.search(r"(?<!\w)" + re.escape(title) + r"(?!\w)", line, re.IGNORECASE):
            return week
    return None


def parse_assessment_candidates(text, default_year):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    candidates = []
    seen = set()

    for _, title, weight, due, week, repeat in plan_rows(weighted_rows(lines, default_year)):
        parts = [(title, weight)]
        if repeat:
            count, each = int(repeat.group(1)), Decimal(repeat.group(2))
            if 2 <= count <= 20 and abs(count * each - weight) <= Decimal("0.5"):
                parts = [(f"{singular(title)} {n}", each) for n in range(1, count + 1)]

        for part_title, part_weight in parts:
            if part_title.lower() in seen:
                continue
            seen.add(part_title.lower())

            part_week = None if due else week or schedule_week(part_title, lines)
            if due:
                issues = ()
            elif part_week:
                issues = (f"due in week {part_week}, enter the date",)
            else:
                issues = ("due date not found",)

            candidates.append(AssessmentCandidate(part_title, part_weight, due, part_week, issues))

    return candidates


def parse_course_details(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()][:60]
    code = name = term = None

    for index, line in enumerate(lines):
        label = NAME.match(line)
        if label and not name:
            name = label.group(1) or (lines[index + 1] if index + 1 < len(lines) else None)

        match = CODE.match(line)
        if match and not code:
            code = (match.group(1) + match.group(2)).upper()
            beside = line[match.end():].split("\t")[0].strip(" :-–|")
            following = lines[index + 1] if index + 1 < len(lines) else ""
            if not name and re.search(r"[A-Za-z]{3}", beside):
                name = beside
            elif not name and ":" not in following and re.search(r"[A-Za-z]{3}", following):
                name = following.split("\t")[0]

        found = TERM.search(line)
        if found and not term:
            term = f"{found.group(1).capitalize()} {found.group(2)}"

    if name:
        name = re.sub(r"\s+Sheridan$", "", name.strip())[:200]
    return CourseDetails(code, name or None, term)


def extract_syllabus(text, default_year):
    return SyllabusExtraction(
        parse_course_details(text),
        parse_assessment_candidates(text, default_year),
    )