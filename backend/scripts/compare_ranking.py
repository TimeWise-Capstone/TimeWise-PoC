"""Compare keyword and hybrid (ML) resource ranking side by side (TIM-310).

Runs every input in INPUTS through the real RecommendResources use case
twice, once with KeywordRankingStrategy and once with the hybrid
semantic strategy, and writes the top-5 titles from each to a CSV,
scored against the expected titles listed for each input.

Scoring:
    Precision@5  relevant titles in the top 5, divided by 5. Inputs with
                 fewer than 5 relevant resources cannot reach 1.0, which
                 affects both strategies the same way.
    RR           1 / position of the first relevant title (0 if none).
                 The MRR in the summary row is the average RR.
    Fallback     a fallback result counts as 0 hits. For inputs with no
                 expected titles, the correct outcome is a fallback, and
                 these are reported separately instead of averaged in.

Usage (from the backend folder):

    python -m scripts.compare_ranking

The catalogue is read from the FA4 seed migration, so no database is
needed. The embedding model is downloaded on first run if it is not
already in the model cache.
"""

# ---------------------------------------------------------------------
# Edit these two settings.
# ---------------------------------------------------------------------

# A file name is saved in this scripts folder. A full path also works.
OUTPUT_CSV = "ranking_comparison.csv"

INPUTS = {
    # input: titles that count as a correct recommendation

    # Exact catalogue topics
    "recursion": [
        "Recursion",
        "MIT 6.0001 Intro to Computer Science and Programming in Python",
        "Khan Academy Algorithms",
        "Divide and Conquer Algorithms",
    ],
    "binary search": [
        "Binary Search",
        "Khan Academy Algorithms",
        "MIT 6.006 Introduction to Algorithms",
    ],
    "sql joins": [
        "SQL Joins",
        "SQL Tutorial",
        "PostgreSQL Tutorial",
        "CS50x Introduction to Computer Science",
        "CS50 on YouTube",
    ],
    "git branching": [
        "Learn Git Branching",
        "Pro Git Book",
    ],
    "react hooks": [
        "React Learn",
    ],
    "linear algebra": [
        "Khan Academy Linear Algebra",
        "3Blue1Brown",
    ],

    # Paraphrases (no exact topic words)
    "recursive functions in java": [
        "Recursion",
        "Learn Java",
        "The Java Tutorials",
    ],
    "finding an item in a sorted list quickly": [
        "Binary Search",
        "Khan Academy Algorithms",
        "MIT 6.006 Introduction to Algorithms",
    ],
    "combining data from two database tables": [
        "SQL Joins",
        "SQL Tutorial",
        "PostgreSQL Tutorial",
    ],
    "working on separate features without breaking main": [
        "Learn Git Branching",
        "Pro Git Book",
    ],
    "making my website layout look nice": [
        "CSS Styling Basics",
        "Structuring Content with HTML",
    ],
    "keeping my web app safe from hackers": [
        "OWASP Top Ten",
    ],
    "teaching a computer to predict house prices": [
        "scikit-learn Getting Started",
        "Machine Learning Specialization",
        "Kaggle Learn",
    ],
    "how do I put my app on the cloud": [
        "AWS Getting Started",
        "Docker Get Started",
    ],
    "what is a derivative": [
        "Khan Academy Calculus 1",
        "3Blue1Brown",
    ],
    "studying for exams without cramming": [
        "Learning How to Learn",
        "Crash Course on YouTube",
    ],
    "shortest path between two cities": [
        "Representing Graphs",
        "Khan Academy Algorithms",
        "MIT 6.006 Introduction to Algorithms",
        "CSES Problem Set",
        "MIT 6.042J Mathematics for Computer Science",
    ],
    "how to manage my time": [
        "Learning How to Learn",
    ],

    # Not in the catalogue (correct answer is a fallback)
    "organic chemistry": [],
    "french grammar": [],
}

# ---------------------------------------------------------------------

import ast
import csv
import time
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from app.application.resources.embedding_ranking import (
    EmbeddingRankingStrategy,
)
from app.application.resources.hybrid_ranking import HybridRankingStrategy
from app.application.resources.ranking import KeywordRankingStrategy
from app.application.resources.recommend_resources import RecommendResources
from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
)
from app.domain.resources.recommendation import (
    RecommendationRequest,
    RecommendationResult,
)
from app.infrastructure.fastembed_embedder import FastEmbedTextEmbedder

SEED_MIGRATION = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "a4f7c2e91b3d_add_fa4_learning_resources.py"
)

# Inputs carry no course or task, so no student data is read.
STUDENT_ID = UUID(int=0)


def load_seed_catalogue() -> tuple[LearningResource, ...]:
    """Build the same resources the migration seeds into the database."""

    tree = ast.parse(SEED_MIGRATION.read_text(encoding="utf-8"))

    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "SEED_RESOURCES"
        ):
            rows = ast.literal_eval(node.value)
            break
    else:
        raise RuntimeError(f"SEED_RESOURCES not found in {SEED_MIGRATION}")

    resources = [
        LearningResource(
            id=uuid5(NAMESPACE_URL, url),
            title=title,
            url=url,
            provider=provider,
            format=ResourceFormat(fmt),
            topics=tuple(topics),
            description=description,
            difficulty=difficulty,
            is_general=general,
        )
        for (
            title, url, provider, fmt, topics,
            description, difficulty, general,
        ) in rows
    ]

    # Same order as SqlAlchemyResourceCatalog.list_active.
    resources.sort(key=lambda resource: resource.title.casefold())

    return tuple(resources)


class SeedCatalog:
    """In-memory stand-in for the database catalogue."""

    def __init__(self, resources: tuple[LearningResource, ...]) -> None:
        self._resources = resources

    def list_active(self) -> tuple[LearningResource, ...]:
        return self._resources

    def get(self, resource_id: UUID) -> LearningResource | None:
        return next(
            (r for r in self._resources if r.id == resource_id),
            None,
        )


class NoStudyContext:
    """Never called, because the inputs have no course or task."""

    def course_context(self, student_id: UUID, course_id: UUID) -> None:
        return None

    def task_context(self, student_id: UUID, task_id: UUID) -> None:
        return None


def titles(result: RecommendationResult) -> list[str]:
    return [item.resource.title for item in result.recommendations]


def format_cell(result: RecommendationResult) -> str:
    joined = "; ".join(titles(result))

    return f"(fallback) {joined}" if result.fallback_used else joined


def score(
    result: RecommendationResult,
    expected: set[str],
) -> tuple[float, float] | None:
    """Precision@5 and reciprocal rank, or None for fallback-only inputs."""

    if not expected:
        return None

    if result.fallback_used:
        return 0.0, 0.0

    top = titles(result)[:5]
    hits = sum(title in expected for title in top)
    rank = next(
        (position for position, title in enumerate(top, 1) if title in expected),
        None,
    )

    return hits / 5, (1 / rank if rank else 0.0)


def score_cells(
    result: RecommendationResult,
    expected: set[str],
) -> list[str]:
    scored = score(result, expected)

    if scored is None:
        verdict = "correct" if result.fallback_used else "missed"
        return [f"fallback {verdict}", ""]

    return [f"{scored[0]:.2f}", f"{scored[1]:.2f}"]


def check_expected_titles(catalogue: "SeedCatalog") -> None:
    known = {resource.title for resource in catalogue.list_active()}
    unknown = sorted(
        {title for wanted in INPUTS.values() for title in wanted} - known
    )

    if unknown:
        raise SystemExit(f"Expected titles not in the catalogue: {unknown}")


def timed(use_case: RecommendResources, request: RecommendationRequest):
    start = time.perf_counter()
    result = use_case.recommend(STUDENT_ID, request)

    return result, (time.perf_counter() - start) * 1000


def main() -> None:
    catalogue = SeedCatalog(load_seed_catalogue())
    check_expected_titles(catalogue)
    context = NoStudyContext()

    print(f"Catalogue: {len(catalogue.list_active())} resources")
    print("Loading embedding model...")

    load_start = time.perf_counter()
    embedder = FastEmbedTextEmbedder()
    load_ms = (time.perf_counter() - load_start) * 1000

    keyword = RecommendResources(catalogue, context, KeywordRankingStrategy())
    hybrid = RecommendResources(
        catalogue,
        context,
        HybridRankingStrategy(EmbeddingRankingStrategy(embedder)),
    )

    # Embed the catalogue once before timing, as the app does after
    # its first request.
    warm_start = time.perf_counter()
    hybrid.recommend(STUDENT_ID, RecommendationRequest(topic="warm up"))
    warm_ms = (time.perf_counter() - warm_start) * 1000

    rows = []
    keyword_times = []
    hybrid_times = []
    hybrid_scores = []
    keyword_scores = []

    for text, wanted in INPUTS.items():
        expected = set(wanted)
        request = RecommendationRequest(topic=text)

        hybrid_result, hybrid_ms = timed(hybrid, request)
        keyword_result, keyword_ms = timed(keyword, request)

        hybrid_times.append(hybrid_ms)
        keyword_times.append(keyword_ms)

        matches = len(set(titles(hybrid_result)) & set(titles(keyword_result)))

        for scores, result in (
            (hybrid_scores, hybrid_result),
            (keyword_scores, keyword_result),
        ):
            scored = score(result, expected)

            if scored is not None:
                scores.append(scored)

        rows.append(
            [
                text,
                format_cell(hybrid_result),
                format_cell(keyword_result),
                matches,
                *score_cells(hybrid_result, expected),
                *score_cells(keyword_result, expected),
                "; ".join(wanted) if wanted else "(none: fallback expected)",
            ]
        )

    def average(scores: list[tuple[float, float]], index: int) -> str:
        return f"{sum(item[index] for item in scores) / len(scores):.3f}"

    rows.append(
        [
            f"AVERAGE ({len(hybrid_scores)} scored inputs)",
            "",
            "",
            "",
            average(hybrid_scores, 0),
            average(hybrid_scores, 1),
            average(keyword_scores, 0),
            average(keyword_scores, 1),
            "",
        ]
    )

    output = Path(__file__).resolve().parent / OUTPUT_CSV
    output.parent.mkdir(parents=True, exist_ok=True)

    # utf-8-sig so Excel opens it with the right encoding.
    with output.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.writer(file)
        writer.writerow(
            [
                "Input",
                "ML (hybrid) top 5",
                "Keyword top 5",
                "Matches",
                "ML P@5",
                "ML RR",
                "Keyword P@5",
                "Keyword RR",
                "Expected titles",
            ]
        )
        writer.writerows(rows)

    print(f"Wrote {len(INPUTS)} inputs to {output}")
    print(
        f"Hybrid:  P@5 {average(hybrid_scores, 0)}  "
        f"MRR {average(hybrid_scores, 1)}"
    )
    print(
        f"Keyword: P@5 {average(keyword_scores, 0)}  "
        f"MRR {average(keyword_scores, 1)}"
    )
    print(f"Model load: {load_ms:.0f} ms (once per server start)")
    print(f"Catalogue embedding: {warm_ms:.0f} ms (first request only)")
    print(
        "Average per query: "
        f"hybrid {sum(hybrid_times) / len(hybrid_times):.1f} ms, "
        f"keyword {sum(keyword_times) / len(keyword_times):.1f} ms"
    )


if __name__ == "__main__":
    main()
