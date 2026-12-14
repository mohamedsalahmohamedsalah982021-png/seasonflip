"""Find the condition blocks in a phBot profile and move them to another season.

A phBot condition block is a JSON object shaped like

    {"Enabled": true,
     "if":   [{"if": 79, "op": 2, "value_1": "", "value_2": ""},   # a weekday
              {"if": 47, "op": 1, "value_1": "23:55", "value_2": ""}],  # a time
     "then": [{"then": 17, "value": "some_action", "value_2": ""}]}

`if: 47` is a time comparison, `if: 75..81` with `op: 2` is a weekday. Moving
a block from one season to the other means remapping the weekday ids (see
`days.py`) and shifting every time by the season offset (see `days.season_delta`).

Blocks are found by shape, not by key name: any object anywhere in the profile
that carries an `if` list of condition entries and a `then` list is treated as
a condition block. That way the tool does not have to guess which key phBot
saves them under, and a profile that nests them differently still migrates.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass

from .clock import hm_to_minutes, shift
from .days import (
    DAY_OP,
    is_day_id,
    other_mode,
    remap_day_id,
    season_delta,
    weekday_name,
)

__all__ = [
    "TIME_CONDITION",
    "Change",
    "Transform",
    "count_blocks",
    "is_condition_block",
    "iter_blocks",
    "transform_document",
]

#: `if` value that makes an entry a time comparison.
TIME_CONDITION = 47

#: The value slots a time comparison can carry.
TIME_VALUE_KEYS = ("value_1", "value_2")


@dataclass(frozen=True, slots=True)
class Change:
    """One value that a migration changes."""

    path: str
    kind: str  # "day" or "time"
    before: object
    after: object
    note: str


@dataclass(frozen=True, slots=True)
class Transform:
    """The migrated document plus what changed and what was left alone."""

    document: dict
    changes: tuple[Change, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        return bool(self.changes)


def _is_entry(node: object) -> bool:
    return isinstance(node, dict) and isinstance(node.get("if"), int) and "op" in node


def is_condition_block(node: object) -> bool:
    """Whether an object looks like a phBot condition block."""
    if not isinstance(node, dict):
        return False
    conditions = node.get("if")
    actions = node.get("then")
    if not isinstance(conditions, list) or not isinstance(actions, list):
        return False
    if not conditions:
        return False
    return any(_is_entry(entry) for entry in conditions)


def _path(parent: str, key: object) -> str:
    if isinstance(key, int):
        return f"{parent}[{key}]"
    return f"{parent}.{key}" if parent else str(key)


def iter_blocks(document: object) -> list[tuple[str, dict]]:
    """Every condition block in a document, with a readable path for each."""
    found: list[tuple[str, dict]] = []

    def walk(node: object, path: str) -> None:
        if is_condition_block(node):
            found.append((path or "<root>", node))  # type: ignore[arg-type]
            return
        if isinstance(node, dict):
            for key, value in node.items():
                walk(value, _path(path, key))
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, _path(path, index))

    walk(document, "")
    return found


def count_blocks(document: object) -> int:
    """How many condition blocks a document holds."""
    return len(iter_blocks(document))


def _migrate_entry(
    entry: dict, path: str, to_mode: str, from_mode: str, delta: int, remap_days: bool
) -> tuple[dict, list[Change], list[str]]:
    """Migrate one `if` entry: a weekday id, a time, or nothing."""
    changes: list[Change] = []
    warnings: list[str] = []
    updated = dict(entry)
    marker = entry.get("if")

    if is_day_id(marker):
        if entry.get("op") != DAY_OP:
            warnings.append(
                f"{path}: day id {marker} carries op {entry.get('op')!r}, not {DAY_OP}, "
                "so it is not a weekday comparison and was left unchanged"
            )
            return updated, changes, warnings
        if not remap_days:
            return updated, changes, warnings
        after = remap_day_id(marker, to_mode, from_mode)
        if after != marker:
            updated["if"] = after
            changes.append(
                Change(
                    path=path,
                    kind="day",
                    before=marker,
                    after=after,
                    note=weekday_name(marker, from_mode),
                )
            )
        return updated, changes, warnings

    if marker == TIME_CONDITION:
        for key in TIME_VALUE_KEYS:
            value = entry.get(key)
            if hm_to_minutes(value) is None:
                continue
            after = shift(value, delta)
            if after != value:
                updated[key] = after
                changes.append(Change(path=f"{path}.{key}", kind="time", before=value, after=after, note=""))
        return updated, changes, warnings

    return updated, changes, warnings


def transform_document(document: dict, to_mode: str, from_mode: str | None = None) -> Transform:
    """Return a migrated copy of `document`, plus the changes it made.

    `from_mode` defaults to the other season. The time shift is the difference
    between the two seasons, so summer -> winter is -60 and winter -> summer is
    +60; using the target season's own offset would leave a migration to summer
    with nothing to move.

    The input is never modified: the caller decides what to do with the copy.
    """
    source = from_mode or other_mode(to_mode)
    delta = season_delta(to_mode) - season_delta(source)
    migrated = copy.deepcopy(document)
    changes: list[Change] = []
    warnings: list[str] = []

    for path, block in iter_blocks(migrated):
        entries = block.get("if")
        if not isinstance(entries, list):
            continue
        # The plugin remaps a day id only inside a block that also carries a time
        # condition (autostyria_only.py, transform_conditions_for_active_schedule_mode:
        # `elif has_time and itype in _SCHED_DAY_WINTER_MAP`). Matching that keeps a
        # migrated profile identical to what the plugin itself would write.
        remap_days = any(isinstance(entry, dict) and entry.get("if") == TIME_CONDITION for entry in entries)
        if not remap_days and any(
            isinstance(entry, dict) and is_day_id(entry.get("if")) and entry.get("op") == DAY_OP for entry in entries
        ):
            warnings.append(
                f"{path}: day ids with no time condition in the block; the plugin leaves those alone "
                "in winter, so they were left alone here too"
            )
        new_entries: list[object] = []
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                new_entries.append(entry)
                continue
            updated, entry_changes, entry_warnings = _migrate_entry(
                entry, f"{path}.if[{index}]", to_mode, source, delta, remap_days
            )
            new_entries.append(updated)
            changes.extend(entry_changes)
            warnings.extend(entry_warnings)
        block["if"] = new_entries

    return Transform(document=migrated, changes=tuple(changes), warnings=tuple(warnings))
