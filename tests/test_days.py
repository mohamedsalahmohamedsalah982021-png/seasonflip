"""The day-id mapping, checked against the formula it was adapted from."""

from __future__ import annotations

import pytest

from seasonflip.days import (
    DAY_ID_BASE,
    DAY_ID_MAX,
    MODE_SUMMER,
    MODE_WINTER,
    day_id,
    day_id_for_weekday,
    is_day_id,
    other_mode,
    remap_day_id,
    season_delta,
    weekday_name,
)


def reference_day_id(weekday_index: int, mode: str) -> int:
    """The formula from striya-plan's `striya_plan.conditions.day_id`, copied as a check."""
    if mode == MODE_WINTER:
        return 75 + ((weekday_index - 1) % 7)
    return 75 + weekday_index


def test_the_ids_span_monday_to_sunday():
    assert DAY_ID_BASE == 75
    assert DAY_ID_MAX == 81
    assert [day_id(index, MODE_SUMMER) for index in range(7)] == list(range(75, 82))


def test_winter_anchors_a_day_earlier():
    assert day_id(4, MODE_WINTER) == 78  # Friday -> Thursday's id
    assert day_id(6, MODE_WINTER) == 80  # Sunday -> Saturday's id


def test_winter_monday_wraps_to_sunday():
    assert day_id(0, MODE_WINTER) == 81


@pytest.mark.parametrize("mode", [MODE_SUMMER, MODE_WINTER])
def test_mapping_matches_the_original_formula(mode):
    for index in range(7):
        assert day_id(index, mode) == reference_day_id(index, mode)


def test_the_winter_table():
    assert {value: remap_day_id(value, MODE_WINTER) for value in range(75, 82)} == {
        75: 81,
        76: 75,
        77: 76,
        78: 77,
        79: 78,
        80: 79,
        81: 80,
    }


def test_the_summer_table():
    assert {value: remap_day_id(value, MODE_SUMMER) for value in range(75, 82)} == {
        75: 76,
        76: 77,
        77: 78,
        78: 79,
        79: 80,
        80: 81,
        81: 75,
    }


def test_a_remap_keeps_the_weekday_and_round_trips():
    for value in range(75, 82):
        winter = remap_day_id(value, MODE_WINTER)
        assert weekday_name(value, MODE_SUMMER) == weekday_name(winter, MODE_WINTER)
        assert remap_day_id(winter, MODE_SUMMER) == value


def test_named_weekdays():
    assert day_id_for_weekday("Friday", MODE_SUMMER) == 79
    assert day_id_for_weekday("Friday", MODE_WINTER) == 78
    assert weekday_name(79, MODE_SUMMER) == "Friday"
    assert weekday_name(78, MODE_WINTER) == "Friday"


def test_only_75_to_81_are_day_ids():
    assert is_day_id(75) and is_day_id(81)
    assert not is_day_id(74) and not is_day_id(82)
    assert not is_day_id(True) and not is_day_id("79") and not is_day_id(None)


def test_season_constants():
    assert season_delta(MODE_WINTER) == -60
    assert season_delta(MODE_SUMMER) == 0
    assert other_mode(MODE_WINTER) == MODE_SUMMER
    assert other_mode(MODE_SUMMER) == MODE_WINTER


def test_unknown_modes_are_rejected():
    with pytest.raises(ValueError):
        day_id(0, "autumn")
    with pytest.raises(ValueError):
        remap_day_id(79, "autumn")
    with pytest.raises(ValueError):
        day_id(7, MODE_SUMMER)
