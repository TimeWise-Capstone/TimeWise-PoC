
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest

from app.domain.planning.priority import (
    FactorContribution,
    PriorityContext,
    PriorityExplanation,
    PriorityFactor,
)


def make_context() -> PriorityContext:
    return PriorityContext(
        evaluated_at=datetime(
            2026, 11, 4, 9, tzinfo=timezone.utc
        ),
        available_minutes_before_deadline=360,
    )


def make_factor(
    factor: PriorityFactor = PriorityFactor.DEADLINE,
    points: Decimal = Decimal("30"),
    reason: str = "Deadline is approaching",
) -> FactorContribution:
    return FactorContribution(
        factor=factor,
        points=points,
        reason=reason,
    )


def test_valid_priority_context() -> None:
    context = make_context()

    assert context.available_minutes_before_deadline == 360


def test_naive_evaluation_time_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        PriorityContext(
            evaluated_at=datetime(2026, 11, 4, 9),
            available_minutes_before_deadline=360,
        )


@pytest.mark.parametrize("minutes", [-1, True, 2.5])
def test_invalid_capacity_is_rejected(minutes) -> None:
    with pytest.raises(ValueError, match="capacity"):
        PriorityContext(
            evaluated_at=datetime(
                2026, 11, 4, 9, tzinfo=timezone.utc
            ),
            available_minutes_before_deadline=minutes,
        )


def test_valid_factor_contribution() -> None:
    item = make_factor()

    assert item.factor == PriorityFactor.DEADLINE
    assert item.points == Decimal("30")


@pytest.mark.parametrize(
    "points",
    [Decimal("-1"), Decimal("NaN"), Decimal("Infinity")],
)
def test_invalid_factor_points_are_rejected(points) -> None:
    with pytest.raises(ValueError, match="Factor points"):
        make_factor(points=points)


def test_blank_explanation_is_rejected() -> None:
    with pytest.raises(ValueError, match="explanation"):
        make_factor(reason="   ")


def test_invalid_factor_name_is_rejected() -> None:
    with pytest.raises(ValueError, match="priority factor"):
        make_factor(factor="unknown")


def test_total_score_matches_factor_contributions() -> None:
    explanation = PriorityExplanation(
        task_id=uuid4(),
        context=make_context(),
        contributions=(
            make_factor(),
            make_factor(
                factor=PriorityFactor.WEIGHT,
                points=Decimal("20"),
                reason="Assessment has meaningful grade weight",
            ),
        ),
    )

    assert explanation.total_score == Decimal("50")
    assert len(explanation.contributions) == 2


def test_empty_contributions_are_rejected() -> None:
    with pytest.raises(ValueError, match="contributions"):
        PriorityExplanation(
            task_id=uuid4(),
            context=make_context(),
            contributions=(),
        )


def test_duplicate_factors_are_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        PriorityExplanation(
            task_id=uuid4(),
            context=make_context(),
            contributions=(
                make_factor(),
                make_factor(),
            ),
        )


def test_invalid_task_id_is_rejected() -> None:
    with pytest.raises(ValueError, match="UUID"):
        PriorityExplanation(
            task_id="invalid",
            context=make_context(),
            contributions=(make_factor(),),
        )


def test_invalid_context_is_rejected() -> None:
    with pytest.raises(ValueError, match="context"):
        PriorityExplanation(
            task_id=uuid4(),
            context=None,
            contributions=(make_factor(),),
        )
