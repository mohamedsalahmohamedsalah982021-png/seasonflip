"""Command line interface for seasonflip.

Four commands, and only one of them can write:

    seasonflip plan    --config DIR --to winter      dry run: the per-character diff
    seasonflip apply   --config DIR --to winter      writes, but only with --write
    seasonflip revert  --config DIR                  restores the last backup, with --write
    seasonflip status  --config DIR                  what is recorded about this config

Exit codes: 0 done, 1 error, 2 refused or nothing to do.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__
from .days import MODES
from .plan import (
    MODE_FILE,
    FilePlan,
    Plan,
    apply_plan,
    build_plan,
    build_revert_plan,
    revert_last,
)
from .profiles import discover_profiles
from .state import load_state

__all__ = ["main"]

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_REFUSED = 2

RESULT_EXIT = {
    "written": EXIT_OK,
    "dry_run": EXIT_REFUSED,
    "nothing_to_do": EXIT_REFUSED,
    "refused": EXIT_REFUSED,
}


def _mode_word(config_dir: Path) -> str:
    path = config_dir / MODE_FILE
    if not path.is_file():
        return "(no mode file)"
    try:
        return path.read_text(encoding="utf-8-sig").strip() or "(empty)"
    except OSError:
        return "(unreadable)"


def _change_table(file: FilePlan, indent: str = "    ") -> list[str]:
    """One line per changed value: where, what kind, before -> after."""
    if not file.changes:
        return [f"{indent}(no change)"]
    width = max(len(change.path) for change in file.changes)
    lines: list[str] = []
    for change in file.changes:
        note = f"  ({change.note})" if change.note else ""
        lines.append(f"{indent}{change.path:<{width}}  {change.kind:<5}{change.before} -> {change.after}{note}")
    return lines


def _plan_lines(plan: Plan, *, heading: str, show_diff: bool = False, trailer: str = "") -> list[str]:
    lines = [heading, f"config: {plan.config_dir}"]
    recorded = plan.recorded_season or "unknown (no migration recorded here)"
    lines.append(f"recorded season: {recorded}")
    detected = plan.detected_season or "unknown (no season-specific time values in these profiles)"
    lines.append(f"detected season: {detected}" + (f" ({plan.detection_detail})" if plan.detected_season else ""))
    lines.append(f"schedule mode file: {_mode_word(plan.config_dir)}")
    lines.append("")
    lines.append(
        f"{len(plan.characters)} character(s), {len(plan.files)} profile file(s), "
        f"{len(plan.changed_files)} with changes"
    )
    lines.append("")

    for character in plan.characters:
        own = [file for file in plan.files if file.profile.character_label == character]
        lines.append(character)
        for file in own:
            changed = f"{len(file.changes)} change(s)" if file.changes else "no change"
            lines.append(f"  {file.profile.relative}  {file.blocks} block(s), {changed}")
            lines.extend(_change_table(file))
        if show_diff:
            for file in own:
                diff = file.diff()
                if diff:
                    lines.append("")
                    lines.append(f"  --- diff {file.profile.relative}")
                    lines.extend(f"  {line}" if line.strip() else "  " for line in diff.rstrip("\n").splitlines())
        lines.append("")

    if plan.notes:
        lines.append("notes")
        lines.extend(f"  - {note}" for note in plan.notes)
        lines.append("")
    if plan.warnings:
        lines.append("warnings")
        lines.extend(f"  - {warning}" for warning in plan.warnings)
        lines.append("")
    if plan.blockers:
        lines.append("blocked")
        lines.extend(f"  - {blocker}" for blocker in plan.blockers)
        lines.append("")

    day_total = sum(len(file.day_changes) for file in plan.files)
    time_total = sum(len(file.time_changes) for file in plan.files)
    summary = f"{len(plan.changed_files)} file(s) would change: {day_total} day id(s), {time_total} time(s)."
    lines.append(f"{summary} {trailer}".rstrip())
    return lines


def _plan_payload(plan: Plan) -> dict:
    return {
        "config": str(plan.config_dir),
        "from": plan.from_mode,
        "to": plan.to_mode,
        "recorded_season": plan.recorded_season,
        "detected_season": plan.detected_season,
        "detection_detail": plan.detection_detail,
        "mode_file": _mode_word(plan.config_dir),
        "characters": list(plan.characters),
        "files": [
            {
                "path": file.profile.relative,
                "character": file.profile.character,
                "server": file.profile.server,
                "kind": file.profile.kind,
                "blocks": file.blocks,
                "changed": file.changed,
                "day_changes": [
                    {"path": change.path, "before": change.before, "after": change.after, "note": change.note}
                    for change in file.day_changes
                ],
                "time_changes": [
                    {"path": change.path, "before": change.before, "after": change.after}
                    for change in file.time_changes
                ],
                "warnings": list(file.warnings),
                "diff": file.diff(),
            }
            for file in plan.files
        ],
        "notes": list(plan.notes),
        "blockers": list(plan.blockers),
        "summary": {
            "characters": len(plan.characters),
            "files": len(plan.files),
            "files_changed": len(plan.changed_files),
            "day_changes": sum(len(file.day_changes) for file in plan.files),
            "time_changes": sum(len(file.time_changes) for file in plan.files),
        },
    }


def _emit(text: str) -> None:
    print(text, end="" if text.endswith("\n") else "\n")


def _cmd_plan(args: argparse.Namespace) -> int:
    plan = build_plan(args.config, args.to, args.from_mode, only=tuple(args.only or ()))
    if args.format == "json":
        _emit(json.dumps(_plan_payload(plan), ensure_ascii=False, indent=2) + "\n")
    else:
        heading = f"seasonflip plan  {plan.from_mode} -> {plan.to_mode}"
        trailer = "" if plan.blockers else "Nothing written."
        _emit("\n".join(_plan_lines(plan, heading=heading, show_diff=args.diff, trailer=trailer)) + "\n")
    return EXIT_REFUSED if plan.blockers else EXIT_OK


def _cmd_apply(args: argparse.Namespace) -> int:
    plan = build_plan(args.config, args.to, args.from_mode, only=tuple(args.only or ()))
    result = apply_plan(plan, write=args.write, force=args.force)

    if args.format == "json":
        payload = _plan_payload(plan)
        payload["result"] = {
            "status": result.status,
            "reason": result.reason,
            "written": list(result.written),
            "backup": result.backup.relative if result.backup else None,
            "migration_id": result.migration_id,
        }
        _emit(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return RESULT_EXIT[result.status]

    if result.status == "written":
        trailer = f"Wrote {len(result.written)} file(s)."
    elif result.status == "dry_run":
        trailer = "Nothing written: pass --write to apply this plan."
    elif result.status == "nothing_to_do":
        trailer = "Nothing to do."
    else:
        trailer = "Refused."
    heading = f"seasonflip apply  {plan.from_mode} -> {plan.to_mode}"
    lines = _plan_lines(plan, heading=heading, show_diff=args.diff, trailer=trailer)
    if result.status == "written":
        lines.append(f"backup: {result.backup.relative}")
        lines.append(
            f"migration {result.migration_id} recorded; "
            f"`seasonflip revert --config {plan.config_dir}` undoes it"
        )
    elif result.status in ("refused", "nothing_to_do"):
        lines.append(f"reason: {result.reason}")
    _emit("\n".join(lines) + "\n")
    return RESULT_EXIT[result.status]


def _cmd_revert(args: argparse.Namespace) -> int:
    plan = build_revert_plan(args.config)
    result = revert_last(args.config, write=args.write, force=args.force)

    if args.format == "json":
        payload = {
            "config": str(plan.config_dir),
            "migration": plan.migration.to_dict() if plan.migration else None,
            "files": [relative for relative, _, _ in plan.files],
            "blockers": list(plan.blockers),
            "diffs": list(plan.diffs),
            "result": {"status": result.status, "reason": result.reason, "written": list(result.written)},
        }
        _emit(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return RESULT_EXIT[result.status]

    if plan.migration is None:
        _emit("seasonflip revert\nnothing to revert: no migration is recorded for this config\n")
        return EXIT_REFUSED

    migration = plan.migration
    lines = [
        f"seasonflip revert  {migration.to_mode} -> {migration.from_mode}",
        f"config: {plan.config_dir}",
        f"last migration {migration.id} at {migration.at}, backup {migration.backup}",
        "",
    ]
    for relative in [relative for relative, _, _ in plan.files]:
        lines.append(f"  {relative}  restore from backup")
    lines.append("")
    for relative, diff in zip([relative for relative, _, _ in plan.files], plan.diffs, strict=True):
        if diff:
            lines.append(f"  --- diff {relative}")
            lines.extend(f"  {line}" if line.strip() else "  " for line in diff.rstrip("\n").splitlines())
            lines.append("")
    if plan.blockers:
        lines.append("blocked")
        lines.extend(f"  - {blocker}" for blocker in plan.blockers)
        lines.append("")
    if result.status == "written":
        lines.append(f"restored {len(result.written)} file(s) from {migration.backup}")
    elif result.status == "dry_run":
        lines.append(f"nothing written: {result.reason}")
    else:
        if result.status == "nothing_to_do":
            lines.append(f"nothing to do: {result.reason}")
        else:
            lines.append(f"refused: {result.reason}")
    _emit("\n".join(lines) + "\n")
    return RESULT_EXIT[result.status]


def _cmd_status(args: argparse.Namespace) -> int:
    base = Path(args.config)
    state = load_state(base)
    profiles = discover_profiles(base) if base.is_dir() else []
    characters = sorted({f"{profile.server}/{profile.character}" for profile in profiles})
    payload = {
        "config": str(base),
        "recorded_season": state.current,
        "mode_file": _mode_word(base),
        "migrations": [migration.to_dict() for migration in state.migrations],
        "open_migrations": sum(1 for migration in state.migrations if migration.open),
        "profiles": [
            {"path": profile.relative, "character": profile.character, "kind": profile.kind} for profile in profiles
        ],
        "characters": characters,
    }
    if args.format == "json":
        _emit(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        return EXIT_OK

    lines = [
        "seasonflip status",
        f"config: {base}",
        f"schedule mode file: {payload['mode_file']}",
        f"recorded season: {state.current or 'unknown (no migration recorded here)'}",
    ]
    for migration in state.migrations:
        state_word = "open" if migration.open else f"reverted {migration.reverted_at}"
        lines.append(
            f"  {migration.at}  {migration.from_mode} -> {migration.to_mode}  "
            f"{len(migration.files)} file(s)  {state_word}  backup {migration.backup}"
        )
    lines.append(f"profiles: {len(profiles)} file(s), {len(characters)} character(s)")
    for character in characters:
        lines.append(f"  {character}")
    _emit("\n".join(lines) + "\n")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="seasonflip",
        description="Move phBot N/Job profile conditions between winter and summer time, with a diff first.",
    )
    parser.add_argument("--version", action="version", version=f"seasonflip {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name, handler, help_text in (
        ("plan", _cmd_plan, "show the per-character diff, change nothing"),
        ("apply", _cmd_apply, "write the migration, but only with --write"),
    ):
        command = subparsers.add_parser(name, help=help_text)
        command.add_argument("--config", required=True, help="path to the phBot config directory")
        command.add_argument("--to", required=True, choices=MODES, help="the season to move the profiles to")
        command.add_argument(
            "--from", dest="from_mode", choices=MODES, help="the season they are in now (default: the other one)"
        )
        command.add_argument("--only", action="append", help="limit to profiles matching this text (repeatable)")
        command.add_argument("--diff", action="store_true", help="also print the unified diff")
        command.add_argument("--format", choices=("text", "json"), default="text")
        command.set_defaults(handler=handler)
        if name == "apply":
            command.add_argument("--write", action="store_true", help="actually write the files")
            command.add_argument("--force", action="store_true", help="ignore the recorded season")

    revert = subparsers.add_parser("revert", help="restore the last migration's backup")
    revert.add_argument("--config", required=True)
    revert.add_argument("--write", action="store_true", help="actually restore the files")
    revert.add_argument("--force", action="store_true", help="restore even if a file changed since")
    revert.add_argument("--format", choices=("text", "json"), default="text")
    revert.set_defaults(handler=_cmd_revert)

    status = subparsers.add_parser("status", help="what is recorded about this config directory")
    status.add_argument("--config", required=True)
    status.add_argument("--format", choices=("text", "json"), default="text")
    status.set_defaults(handler=_cmd_status)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except (OSError, ValueError) as error:
        print(f"seasonflip: {error}", file=sys.stderr)
        return EXIT_ERROR
