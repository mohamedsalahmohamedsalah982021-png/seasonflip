"""Guess which season a profile's conditions are in, from its own time values.

A profile does not say which season it was written for, and getting the
direction wrong shifts every time a second time. The plugin's fixed times do
say it, though: the BarSaver windows and the Striya prepare time are constants
in the plugin source, and each of them has a summer value and a winter value
exactly one hour apart.

    summer  01:48 01:53 08:58 09:05 23:55
    winter  00:48 00:53 07:58 08:05 22:55

So the tool counts how many of those it finds in a profile's time conditions.
Two or more on one side and none on the other is a season; anything less is
"unknown" and the tool says so instead of guessing. This is evidence to warn
with, never a substitute for `--from` when the caller knows.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .conditions import TIME_CONDITION, iter_blocks
from .days import MODE_SUMMER, MODE_WINTER

__all__ = [
    "MIN_EVIDENCE",
    "SUMMER_SIGNATURES",
    "WINTER_SIGNATURES",
    "SeasonGuess",
    "guess_season",
    "time_values",
]

#: Time values that only appear in a summer profile.
SUMMER_SIGNATURES = frozenset({"01:48", "01:53", "08:58", "09:05", "23:55"})

#: The same values one hour earlier, which only appear in a winter profile.
WINTER_SIGNATURES = frozenset({"00:48", "00:53", "07:58", "08:05", "22:55"})

#: How many signature values one side needs before the tool will name a season.
MIN_EVIDENCE = 2


@dataclass(frozen=True, slots=True)
class SeasonGuess:
    """What the time values say about a profile's season."""

    season: str | None
    summer_hits: int = 0
    winter_hits: int = 0

    @property
    def known(self) -> bool:
        return self.season is not None

    @property
    def detail(self) -> str:
        return f"{self.summer_hits} summer value(s), {self.winter_hits} winter value(s)"


def time_values(document: dict) -> list[str]:
    """Every `HH:MM` a document's condition blocks compare against."""
    found: list[str] = []
    for _, block in iter_blocks(document):
        for entry in block.get("if") or []:
            if not isinstance(entry, dict) or entry.get("if") != TIME_CONDITION:
                continue
            for key in ("value_1", "value_2"):
                value = entry.get(key)
                if isinstance(value, str) and value.strip():
                    found.append(value.strip())
    return found


def guess_season(documents: Iterable[dict]) -> SeasonGuess:
    """Guess a season from one document or a whole config's worth of them."""
    summer = winter = 0
    for document in documents:
        for value in time_values(document):
            if value in SUMMER_SIGNATURES:
                summer += 1
            elif value in WINTER_SIGNATURES:
                winter += 1
    if summer >= MIN_EVIDENCE and winter == 0:
        return SeasonGuess(MODE_SUMMER, summer, winter)
    if winter >= MIN_EVIDENCE and summer == 0:
        return SeasonGuess(MODE_WINTER, summer, winter)
    return SeasonGuess(None, summer, winter)
