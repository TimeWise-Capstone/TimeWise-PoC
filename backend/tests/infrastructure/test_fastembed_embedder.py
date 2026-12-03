"""Checks against the real embedding model.

Skipped unless TIMEWISE_RUN_MODEL_TESTS=1, because the first run
downloads about 90 MB. Run locally after installing requirements:

    TIMEWISE_RUN_MODEL_TESTS=1 python -m pytest tests/infrastructure/test_fastembed_embedder.py
"""

import os

import pytest

from app.application.resources.embedding_ranking import cosine_similarity


pytestmark = pytest.mark.skipif(
    os.environ.get("TIMEWISE_RUN_MODEL_TESTS") != "1",
    reason="Set TIMEWISE_RUN_MODEL_TESTS=1 to run real-model tests",
)


@pytest.fixture(scope="module")
def embedder():
    from app.infrastructure.fastembed_embedder import FastEmbedTextEmbedder

    return FastEmbedTextEmbedder()


def test_returns_one_384_dimension_vector_per_text(embedder) -> None:
    vectors = embedder.embed(["recursion", "sql joins"])

    assert len(vectors) == 2
    assert all(len(vector) == 384 for vector in vectors)


def test_empty_input_returns_no_vectors(embedder) -> None:
    assert embedder.embed([]) == []


def test_related_phrases_score_higher_than_unrelated(embedder) -> None:
    query, related, unrelated = embedder.embed(
        [
            "rate of change",
            "Derivatives in calculus",
            "Writing SQL joins across database tables",
        ]
    )

    assert cosine_similarity(query, related) > cosine_similarity(
        query, unrelated
    )
