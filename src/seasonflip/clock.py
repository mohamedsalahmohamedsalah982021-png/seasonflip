"""Clock arithmetic for `HH:MM` wall-clock strings.

Adapted from `striya_plan.timeutil` in striya-plan (MIT, see LICENSE): the
plugin stores every schedule time as a local `HH:MM` string, and its windows
wrap past midnight, so minutes-since-midnight is the only representation that
keeps the arithmetic a single comparison.
"""

from __future__ import annotations

__all__ = ["DAY_MINUTES", "hm_to_minutes", "minutes_to_hm", "shift"]

DAY_MINUTES = 24 * 60


def hm_to_minutes(value: object) -> int | None:
    """Parse "H:MM" or "HH:MM" into minutes since midnight, or None if it is not one."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if len(text) not in (4, 5) or text.count(":") != 1:
        return None
    hours, _, minutes = text.partition(":")
    if not (hours.isdigit() and minutes.isdigit()):
        return None
    hour, minute = int(hours), int(minutes)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def minutes_to_hm(total: int) -> str:
    """Format minutes since midnight as HH:MM, wrapping across days."""
    value = int(total) % DAY_MINUTES
    return f"{value // 60:02d}:{value % 60:02d}"


def shift(hm: str, delta_minutes: int) -> str:
    """Move a wall-clock time by a number of minutes, wrapping at midnight."""
    base = hm_to_minutes(hm)
    if base is None:
        raise ValueError(f"not a valid HH:MM time: {hm!r}")
    return minutes_to_hm(base + int(delta_minutes))
