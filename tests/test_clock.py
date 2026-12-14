"""Wall-clock arithmetic."""

from __future__ import annotations

import pytest

from seasonflip.clock import hm_to_minutes, minutes_to_hm, shift


@pytest.mark.parametrize(
    ("value", "expected"),
    [("00:00", 0), ("23:55", 1435), ("7:05", 425), ("12:30", 750), ("00:60", None), ("24:00", None),
     ("", None), ("abc", None), ("1:2", None), (None, None), (930, None)],
)
def test_hm_to_minutes(value, expected):
    assert hm_to_minutes(value) == expected


def test_minutes_to_hm_wraps_across_midnight():
    assert minutes_to_hm(0) == "00:00"
    assert minutes_to_hm(1440) == "00:00"
    assert minutes_to_hm(-1) == "23:59"
    assert minutes_to_hm(-60) == "23:00"


def test_shift_moves_back_an_hour_over_midnight():
    assert shift("00:35", -60) == "23:35"
    assert shift("00:00", -60) == "23:00"
    assert shift("01:05", -60) == "00:05"


def test_shift_is_reversible():
    for value in ("00:00", "00:35", "23:55", "12:00"):
        assert shift(shift(value, -60), 60) == value


def test_shift_rejects_a_bad_time():
    with pytest.raises(ValueError):
        shift("25:00", -60)
