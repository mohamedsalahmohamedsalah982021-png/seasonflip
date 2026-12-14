"""The phBot condition day ids, and how they move between the two seasons.

Adapted from `striya_plan.conditions` in striya-plan (MIT, see LICENSE), which
already encoded this once so it would stop being re-derived every season:

    weekday 0 is Monday and phBot's day id is `75 + weekday`  ->  Monday 75 ... Sunday 81
    a summer condition fires on the day it names
    a winter condition is anchored one day earlier, because a session that
    starts at 23:00 belongs to the previous day in phBot's condition language,
    so its day id is `75 + ((weekday - 1) % 7)` (Monday wraps to Sunday, 81)

This module keeps that mapping and its inverse, so a migration is a lookup and
not a rewrite of the reasoning. `tests/test_days.py` checks the lookup against
a reference copy of the original formula.
"""

from __future__ import annotations

__all__ = [
    "DAY_ID_BASE",
    "DAY_ID_MAX",
    "DAY_OP",
    "MODE_SUMMER",
    "MODE_WINTER",
    "MODES",
    "WEEKDAYS",
    "day_id",
    "day_id_for_weekday",
    "is_day_id",
    "remap_day_id",
    "season_delta",
    "other_mode",
    "weekday_index",
    "weekday_name",
]

#: Monday.
DAY_ID_BASE = 75
#: Sunday.
DAY_ID_MAX = 81
#: `op` that makes an `if` entry a weekday comparison.
DAY_OP = 2

MODE_SUMMER = "summer"
MODE_WINTER = "winter"
MODES = (MODE_SUMMER, MODE_WINTER)

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


def _check_mode(mode: str) -> str:
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}, got {mode!r}")
    return mode


def other_mode(mode: str) -> str:
    """The season a migration moves away from when it targets `mode`."""
    return MODE_SUMMER if _check_mode(mode) == MODE_WINTER else MODE_WINTER


def season_delta(mode: str) -> int:
    """Minutes every condition time moves in a season: -60 in winter, 0 in summer."""
    return -60 if _check_mode(mode) == MODE_WINTER else 0


def day_id(weekday_index: int, mode: str) -> int:
    """The phBot day id for a weekday (0 = Monday) in a season."""
    if not 0 <= weekday_index <= 6:
        raise ValueError("weekday_index must be 0..6")
    if _check_mode(mode) == MODE_WINTER:
        return DAY_ID_BASE + ((weekday_index - 1) % 7)
    return DAY_ID_BASE + weekday_index


def day_id_for_weekday(name: str, mode: str) -> int:
    """The day id for a weekday name such as "Friday"."""
    try:
        index = WEEKDAYS.index(name)
    except ValueError:
        raise ValueError(f"not a weekday name: {name!r}") from None
    return day_id(index, mode)


def is_day_id(value: object) -> bool:
    """Whether a value is one of the weekday day ids."""
    return isinstance(value, int) and not isinstance(value, bool) and DAY_ID_BASE <= value <= DAY_ID_MAX


def weekday_index(day_id_value: int, mode: str) -> int:
    """Which weekday (0 = Monday) a day id means in a season."""
    if not is_day_id(day_id_value):
        raise ValueError(f"not a day id: {day_id_value!r}")
    offset = day_id_value - DAY_ID_BASE
    if _check_mode(mode) == MODE_WINTER:
        return (offset + 1) % 7
    return offset


def weekday_name(day_id_value: int, mode: str) -> str:
    """The weekday a day id stands for in a season."""
    return WEEKDAYS[weekday_index(day_id_value, mode)]


def remap_day_id(day_id_value: int, to_mode: str, from_mode: str | None = None) -> int:
    """The same weekday's day id in another season.

    Summer -> winter moves the id one day earlier (79 Friday -> 78), winter ->
    summer one day later (78 -> 79), and both wrap: summer Monday 75 becomes
    winter Sunday 81, winter Sunday 80 becomes summer Monday 75.

    `from_mode` defaults to the other season, which is what a migration between
    the two always means; passing it makes the pair explicit.
    """
    source = from_mode or other_mode(to_mode)
    if source == to_mode:
        raise ValueError("from_mode and to_mode must be different seasons")
    return day_id(weekday_index(day_id_value, source), to_mode)
