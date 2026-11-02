
from datetime import datetime, timezone
from uuid import UUID

import pytest

from app.domain.planning.availability import AvailabilityWindow
from app.domain.planning.commitment import Commitment
from app.domain.planning.time_interval import TimeInterval


STUDENT_ID = UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
WINDOW_ID = UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
COMMITMENT_ID = UUID("cccccccc-cccc-4ccc-8ccc-cccccccccccc")


def interval(start: int = 9, end: int = 12) -> TimeInterval:
    return TimeInterval(
        datetime(2026, 11, 4, start, tzinfo=timezone.utc),
        datetime(2026, 11, 4, end, tzinfo=timezone.utc),
    )


def make_window(**changes) -> AvailabilityWindow:
    data = {
        "id": WINDOW_ID,
        "student_id": STUDENT_ID,
        "interval": interval(),
    }
    data.update(changes)
    return AvailabilityWindow(**data)


def make_commitment(**changes) -> Commitment:
    data = {
        "id": COMMITMENT_ID,
        "student_id": STUDENT_ID,
        "title": "Cloud Computing Lecture",
        "interval": interval(10, 11),
    }
    data.update(changes)
    return Commitment(**data)


def test_availability_belongs_to_student() -> None:
    window = make_window()

    assert window.student_id == STUDENT_ID
    assert window.interval.duration.total_seconds() == 10800


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "invalid"},
        {"student_id": "invalid"},
        {"interval": None},
    ],
)
def test_invalid_availability_is_rejected(changes) -> None:
    with pytest.raises(ValueError):
        make_window(**changes)


def test_commitment_is_unconfirmed_by_default() -> None:
    commitment = make_commitment()

    assert commitment.confirmed is False


def test_commitment_confirmation_is_immutable() -> None:
    original = make_commitment()
    confirmed = original.confirm()

    assert original.confirmed is False
    assert confirmed.confirmed is True
    assert confirmed.id == original.id


def test_commitment_title_is_trimmed() -> None:
    commitment = make_commitment(title="  Work Shift  ")

    assert commitment.title == "Work Shift"


@pytest.mark.parametrize("title", ["", "   "])
def test_blank_commitment_title_is_rejected(title) -> None:
    with pytest.raises(ValueError, match="title"):
        make_commitment(title=title)


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "invalid"},
        {"student_id": "invalid"},
    ],
)
def test_invalid_commitment_identifiers_are_rejected(changes) -> None:
    with pytest.raises(ValueError):
        make_commitment(**changes)


def test_invalid_commitment_interval_is_rejected() -> None:
    with pytest.raises(ValueError, match="TimeInterval"):
        make_commitment(interval=None)


def test_invalid_confirmation_flag_is_rejected() -> None:
    with pytest.raises(ValueError, match="boolean"):
        make_commitment(confirmed="yes")


def test_commitment_can_overlap_availability() -> None:
    window = make_window()
    commitment = make_commitment(confirmed=True)

    assert window.interval.overlaps(commitment.interval)
