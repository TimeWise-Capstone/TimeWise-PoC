
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest

from app.domain.planning.study_block import StudyBlock
from app.domain.planning.study_plan import StudyPlan
from app.domain.planning.time_interval import TimeInterval


STUDENT = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
OTHER = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")


def at(hour: int, minute: int = 0) -> datetime:
    return datetime(
        2026, 11, 4, hour, minute, tzinfo=timezone.utc
    )


def make_block(identifier: int, start=9, end=10, **changes):
    data = {
        "id": UUID(int=identifier),
        "student_id": STUDENT,
        "task_id": UUID(int=100 + identifier),
        "interval": TimeInterval(at(start), at(end)),
    }
    data.update(changes)
    return StudyBlock(**data)


def make_plan(**changes):
    data = {
        "id": UUID(int=500),
        "student_id": STUDENT,
        "blocks": (),
    }
    data.update(changes)
    return StudyPlan(**data)


def test_block_carries_task_and_duration() -> None:
    block = make_block(1)

    assert block.student_id == STUDENT
    assert block.task_id == UUID(int=101)
    assert block.duration == timedelta(hours=1)


@pytest.mark.parametrize("field", ["id", "student_id", "task_id"])
def test_invalid_block_identifiers_are_rejected(field) -> None:
    with pytest.raises(ValueError, match="UUID"):
        make_block(1, **{field: "invalid"})


def test_invalid_block_interval_is_rejected() -> None:
    with pytest.raises(ValueError, match="TimeInterval"):
        make_block(1, interval=None)


def test_empty_study_plan_is_valid() -> None:
    plan = make_plan()

    assert plan.blocks == ()
    assert plan.total_duration == timedelta()


def test_total_study_duration() -> None:
    plan = make_plan(
        blocks=(
            make_block(1, 9, 10),
            make_block(2, 11, 13),
        )
    )

    assert plan.total_duration == timedelta(hours=3)


def test_blocks_are_ordered_chronologically() -> None:
    later = make_block(1, 13, 14)
    earlier = make_block(2, 9, 10)

    plan = make_plan(blocks=(later, earlier))

    assert plan.blocks == (earlier, later)


def test_adjacent_blocks_are_allowed() -> None:
    plan = make_plan(
        blocks=(
            make_block(1, 9, 10),
            make_block(2, 10, 11),
        )
    )

    assert len(plan.blocks) == 2


def test_overlapping_blocks_are_rejected() -> None:
    with pytest.raises(ValueError, match="overlap"):
        make_plan(
            blocks=(
                make_block(1, 9, 11),
                make_block(2, 10, 12),
            )
        )


def test_overlap_is_detected_across_timezones() -> None:
    eastern = timezone(timedelta(hours=-5))

    first = make_block(1, 14, 15)

    second = make_block(
        2,
        interval=TimeInterval(
            datetime(2026, 11, 4, 9, 30, tzinfo=eastern),
            datetime(2026, 11, 4, 10, 30, tzinfo=eastern),
        ),
    )

    with pytest.raises(ValueError, match="overlap"):
        make_plan(blocks=(first, second))


def test_duplicate_block_identifiers_are_rejected() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        make_plan(
            blocks=(
                make_block(1, 9, 10),
                make_block(1, 11, 12),
            )
        )


def test_block_from_another_student_is_rejected() -> None:
    with pytest.raises(ValueError, match="another student"):
        make_plan(
            blocks=(
                make_block(1, student_id=OTHER),
            )
        )


def test_non_tuple_block_collection_is_rejected() -> None:
    with pytest.raises(ValueError, match="tuple"):
        make_plan(blocks=[make_block(1)])


def test_invalid_block_entry_is_rejected() -> None:
    with pytest.raises(ValueError, match="StudyBlock"):
        make_plan(blocks=("invalid",))


@pytest.mark.parametrize("field", ["id", "student_id"])
def test_invalid_plan_identifiers_are_rejected(field) -> None:
    with pytest.raises(ValueError, match="UUID"):
        make_plan(**{field: "invalid"})


def test_adding_block_does_not_mutate_original_plan() -> None:
    original = make_plan()
    block = make_block(1)

    updated = original.with_block(block)

    assert original.blocks == ()
    assert updated.blocks == (block,)
    assert updated.total_duration == timedelta(hours=1)
    assert updated.id == original.id


def test_adding_overlapping_block_is_rejected() -> None:
    plan = make_plan(
        blocks=(make_block(1, 9, 11),)
    )

    with pytest.raises(ValueError, match="overlap"):
        plan.with_block(make_block(2, 10, 12))

    assert len(plan.blocks) == 1
