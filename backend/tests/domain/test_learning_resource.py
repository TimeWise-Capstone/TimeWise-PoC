from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.domain.resources.learning_resource import (
    LearningResource,
    ResourceFormat,
    tokenize,
)
from app.domain.resources.recommendation import RecommendationRequest
from app.domain.resources.resource_feedback import ResourceFeedback


RESOURCE_ID = UUID("33333333-3333-4333-8333-333333333333")


def make_resource(**changes: object) -> LearningResource:
    data = {
        "id": RESOURCE_ID,
        "title": "Recursion for Beginners",
        "url": "https://example.edu/recursion",
        "provider": "Example University",
        "format": ResourceFormat.VIDEO,
        "topics": ("Recursion", "recursion", " Base Case "),
        "description": "Walks through call stacks and base cases.",
        "difficulty": 2,
    }
    data.update(changes)
    return LearningResource(**data)


def test_tokenize_lowercases_and_drops_stop_words() -> None:
    assert tokenize("Help me with SQL Joins and C++") == frozenset(
        {"sql", "joins", "c++"}
    )


def test_resource_normalizes_and_deduplicates_topics() -> None:
    resource = make_resource()

    assert resource.topics == ("recursion", "base case")
    assert resource.topic_terms == frozenset({"recursion", "base", "case"})


@pytest.mark.parametrize(
    "url",
    ["http://example.edu/x", "ftp://example.edu", "not a url"],
)
def test_resource_requires_https_url(url: str) -> None:
    with pytest.raises(ValueError, match="https"):
        make_resource(url=url)


def test_resource_requires_topic() -> None:
    with pytest.raises(ValueError, match="topic"):
        make_resource(topics=("  ",))


@pytest.mark.parametrize("difficulty", [0, 6])
def test_resource_difficulty_range(difficulty: int) -> None:
    with pytest.raises(ValueError, match="difficulty"):
        make_resource(difficulty=difficulty)


def test_request_trims_topic_and_extracts_keywords() -> None:
    request = RecommendationRequest(topic="  Binary search trees  ")

    assert request.topic == "Binary search trees"
    assert request.keywords == frozenset({"binary", "search", "trees"})


@pytest.mark.parametrize("topic", ["", "a", "the and of", "x" * 201])
def test_request_rejects_unusable_topic(topic: str) -> None:
    with pytest.raises(ValueError):
        RecommendationRequest(topic=topic)


def test_request_rejects_bad_difficulty() -> None:
    with pytest.raises(ValueError, match="Difficulty"):
        RecommendationRequest(topic="recursion", difficulty=9)


def test_feedback_requires_timezone_aware_time() -> None:
    with pytest.raises(ValueError, match="timezone"):
        ResourceFeedback(
            id=RESOURCE_ID,
            resource_id=RESOURCE_ID,
            helpful=True,
            topic="recursion",
            recorded_at=datetime(2026, 11, 12, 12),
        )


def test_feedback_blank_comment_becomes_none() -> None:
    feedback = ResourceFeedback(
        id=RESOURCE_ID,
        resource_id=RESOURCE_ID,
        helpful=False,
        topic="recursion",
        recorded_at=datetime(2026, 11, 12, 12, tzinfo=timezone.utc),
        comment="   ",
    )

    assert feedback.comment is None
