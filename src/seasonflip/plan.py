"""Plan a season migration, write it, and undo it.

The three steps are deliberately separate:

* `build_plan` reads the profiles and works out, per character and per file,
  exactly which values change. It touches nothing on disk.
* `apply_plan` writes the plan, and only when it is told to. It backs up the
  originals first, writes atomically, reads each file back to check it parses,
  and records the migration in `.seasonflip/state.json`.
* `revert_last` puts the recorded backup back, refusing when a file changed
  since the migration unless it is told to force.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .backup import BackupRecord, create_backup
from .conditions import Change, count_blocks, transform_document
from .days import MODE_SUMMER, MODE_WINTER, MODES, other_mode
from .diff import unified_diff
from .profiles import ProfileFile, discover_profiles, dump_document
from .season_detect import guess_season
from .state import Migration, file_sha256, load_state, save_state, state_dir

__all__ = [
    "MODE_FILE",
    "ApplyResult",
    "FilePlan",
    "Plan",
    "RevertPlan",
    "apply_plan",
    "build_plan",
    "build_revert_plan",
    "revert_last",
]

#: The plugin's own schedule-mode file, reported on but never rewritten.
MODE_FILE = "AutoParty_ScheduleMode.txt"


@dataclass(frozen=True, slots=True)
class FilePlan:
    """What one profile file becomes."""

    profile: ProfileFile
    text_after: str
    document_after: dict
    blocks: int = 0
    changes: tuple[Change, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def changed(self) -> bool:
        return self.text_after != self.profile.text

    @property
    def day_changes(self) -> tuple[Change, ...]:
        return tuple(change for change in self.changes if change.kind == "day")

    @property
    def time_changes(self) -> tuple[Change, ...]:
        return tuple(change for change in self.changes if change.kind == "time")

    def diff(self, *, context: int = 3) -> str:
        return unified_diff(
            self.profile.text,
            self.text_after,
            from_label=f"a/{self.profile.relative}",
            to_label=f"b/{self.profile.relative}",
            context=context,
        )


@dataclass(frozen=True, slots=True)
class Plan:
    """Everything a migration would do, before it does any of it."""

    config_dir: Path
    to_mode: str
    from_mode: str
    files: tuple[FilePlan, ...] = ()
    blockers: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    recorded_season: str | None = None
    detected_season: str | None = None
    detection_detail: str = ""

    @property
    def changed_files(self) -> tuple[FilePlan, ...]:
        return tuple(file for file in self.files if file.changed)

    @property
    def changes(self) -> tuple[Change, ...]:
        return tuple(change for file in self.files for change in file.changes)

    @property
    def warnings(self) -> tuple[str, ...]:
        return tuple(f"{file.profile.relative}: {warning}" for file in self.files for warning in file.warnings)

    @property
    def has_work(self) -> bool:
        return bool(self.changed_files)

    @property
    def characters(self) -> tuple[str, ...]:
        seen: list[str] = []
        for file in self.files:
            if file.profile.character_label not in seen:
                seen.append(file.profile.character_label)
        return tuple(seen)


def _mode_from_file(config_dir: Path) -> str:
    """What the plugin's schedule-mode file says, as a plain word."""
    path = config_dir / MODE_FILE
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8-sig").strip().lower()
    except OSError:
        return ""


def _matches(profile: ProfileFile, only: tuple[str, ...]) -> bool:
    """Whether a profile is in scope for a --only filter."""
    if not only:
        return True
    haystack = f"{profile.relative} {profile.label}".lower()
    return any(needle.lower() in haystack for needle in only)


def build_plan(
    config_dir: str | Path,
    to_mode: str,
    from_mode: str | None = None,
    *,
    only: tuple[str, ...] = (),
) -> Plan:
    """Work out what moving the profiles to `to_mode` would change."""
    if to_mode not in MODES:
        raise ValueError(f"--to must be one of {MODES}, got {to_mode!r}")
    if from_mode is not None and from_mode not in MODES:
        raise ValueError(f"--from must be one of {MODES}, got {from_mode!r}")
    if from_mode is not None and from_mode == to_mode:
        raise ValueError("--from and --to cannot be the same season")

    base = Path(config_dir)
    source = from_mode or other_mode(to_mode)
    state = load_state(base)
    blockers: list[str] = []
    notes: list[str] = []

    if from_mode is not None and state.current is not None and state.current != from_mode:
        blockers.append(
            f"you asked to migrate from {from_mode}, but seasonflip last left this config in "
            f"{state.current} (see {state_dir(base).name}/state.json)"
        )
    if from_mode is None and state.current == to_mode:
        open_migration = state.last_open
        if open_migration is not None:
            blockers.append(
                f"this config was already migrated to {to_mode} on {open_migration.at}; "
                "run `seasonflip revert` first, or pass --force if the profiles really are back "
                "in the other season"
            )
        else:
            blockers.append(
                f"the record says this config is already in {to_mode} (the migration that put it there "
                f"was reverted); pass --force only if the profiles are really in "
                f"{other_mode(to_mode)} now"
            )

    profiles = [profile for profile in discover_profiles(base) if _matches(profile, only)]
    guess = guess_season(profile.document for profile in profiles)
    if guess.known and guess.season != source:
        blockers.append(
            f"these profiles already look like {guess.season} ({guess.detail}); migrating them to "
            f"{to_mode} would shift every time a second time. Run with --to {source} instead, "
            "or pass --force if the guess is wrong"
        )

    files: list[FilePlan] = []
    for profile in profiles:
        transform = transform_document(profile.document, to_mode, source)
        text_after = dump_document(
            transform.document,
            indent=profile.indent,
            trailing_newline=profile.trailing_newline,
            bom=profile.had_bom,
        )
        file_plan = FilePlan(
            profile=profile,
            text_after=text_after,
            document_after=transform.document,
            blocks=count_blocks(profile.document),
            changes=transform.changes,
            warnings=transform.warnings,
        )
        if not transform.changes and not transform.warnings:
            notes.append(f"{profile.character_label}: no condition blocks found, nothing to move")
        files.append(file_plan)

    if not files and only:
        blockers.append(f"no profile matches --only {', '.join(only)} in {base}")
    elif not files:
        blockers.append(f"no .N.json or .Job.json profile files in {base}")

    mode_word = _mode_from_file(base)
    if mode_word in (MODE_SUMMER, MODE_WINTER) and mode_word != to_mode:
        notes.append(
            f"{MODE_FILE} says {mode_word}; this migration writes {to_mode} conditions. "
            "seasonflip does not change that file: set the schedule mode in the plugin so the two agree."
        )
    elif mode_word.startswith("auto"):
        notes.append(
            f"{MODE_FILE} says {mode_word}; the plugin follows Egypt DST on its own, "
            f"so these profiles now hold {to_mode} conditions and will be wrong for the other half of the year."
        )

    return Plan(
        config_dir=base,
        to_mode=to_mode,
        from_mode=source,
        files=tuple(files),
        blockers=tuple(blockers),
        notes=tuple(notes),
        recorded_season=state.current,
        detected_season=guess.season,
        detection_detail=guess.detail,
    )


@dataclass(frozen=True, slots=True)
class ApplyResult:
    """What an apply did, or why it did not."""

    status: str  # "written" | "dry_run" | "nothing_to_do" | "refused"
    plan: Plan | None = None
    backup: BackupRecord | None = None
    written: tuple[str, ...] = ()
    reason: str = ""
    migration_id: str = ""


def _atomic_write(path: Path, data: bytes) -> None:
    """Write bytes to `path` through a temporary file in the same folder."""
    temporary = path.with_name(f"{path.name}.seasonflip.tmp")
    temporary.write_bytes(data)
    if path.exists():
        shutil.copymode(path, temporary)
    os.replace(temporary, path)


def apply_plan(
    plan: Plan,
    *,
    write: bool = False,
    force: bool = False,
    moment: datetime | None = None,
) -> ApplyResult:
    """Write a plan, or report what would happen when `write` is false."""
    if plan.blockers and not force:
        return ApplyResult(status="refused", plan=plan, reason="; ".join(plan.blockers))
    if not plan.has_work:
        return ApplyResult(status="nothing_to_do", plan=plan, reason="every profile is already in that season")
    if not write:
        return ApplyResult(status="dry_run", plan=plan, reason="pass --write to apply this plan")

    originals = {file.profile.relative: file.profile.text.encode("utf-8") for file in plan.changed_files}
    for file in plan.changed_files:
        if file.profile.had_bom:
            originals[file.profile.relative] = b"\xef\xbb\xbf" + originals[file.profile.relative]

    backup = create_backup(
        plan.config_dir,
        originals,
        reason="migration",
        from_mode=plan.from_mode,
        to_mode=plan.to_mode,
        moment=moment,
    )

    written: list[str] = []
    records: list[dict] = []
    for file in plan.changed_files:
        target = plan.config_dir / file.profile.relative
        before = file.profile.text.encode("utf-8")
        after = file.text_after.encode("utf-8")
        _atomic_write(target, after)
        parsed = json.loads(target.read_bytes().decode("utf-8-sig"))
        if parsed != file.document_after:
            raise RuntimeError(f"{file.profile.relative}: written file does not read back as the planned document")
        written.append(file.profile.relative)
        records.append(
            {
                "path": file.profile.relative,
                "sha256_before": file_sha256(before),
                "sha256_after": file_sha256(after),
            }
        )

    migration = Migration(
        id=uuid.uuid4().hex[:12],
        from_mode=plan.from_mode,
        to_mode=plan.to_mode,
        at=(moment or datetime.now(timezone.utc)).isoformat().replace("+00:00", "Z"),
        backup=backup.relative,
        files=records,
    )
    state = load_state(plan.config_dir)
    state.push(migration)
    save_state(plan.config_dir, state)

    return ApplyResult(
        status="written",
        plan=plan,
        backup=backup,
        written=tuple(written),
        migration_id=migration.id,
    )


@dataclass(frozen=True, slots=True)
class RevertPlan:
    """What undoing the last migration would restore."""

    config_dir: Path
    migration: Migration | None
    files: tuple[tuple[str, str, str], ...] = ()  # (relative, current text, backup text)
    blockers: tuple[str, ...] = ()

    @property
    def diffs(self) -> tuple[str, ...]:
        return tuple(
            unified_diff(current, backup, from_label=f"a/{relative}", to_label=f"b/{relative}")
            for relative, current, backup in self.files
        )


def build_revert_plan(config_dir: str | Path) -> RevertPlan:
    """Work out what `revert` would put back, and whether it is safe to."""
    base = Path(config_dir)
    state = load_state(base)
    migration = state.last_open
    if migration is None:
        return RevertPlan(config_dir=base, migration=None, blockers=("nothing to revert: no migration is recorded",))

    blockers: list[str] = []
    files: list[tuple[str, str, str]] = []
    backup_root = base / migration.backup
    for record in migration.files:
        relative = str(record.get("path", ""))
        current_path = base / relative
        backup_path = backup_root / "files" / relative
        if not backup_path.is_file():
            blockers.append(f"{relative}: the backup {migration.backup} does not hold this file")
            continue
        if not current_path.is_file():
            blockers.append(f"{relative}: the file is gone; restore it from {migration.backup} by hand")
            continue
        current = current_path.read_bytes()
        if file_sha256(current) != record.get("sha256_after") and not blockers:
            blockers.append(
                f"{relative}: changed since the migration (sha256 does not match), "
                "so reverting would discard an edit made afterwards; pass --force to restore the backup anyway"
            )
        files.append((relative, current.decode("utf-8-sig"), backup_path.read_bytes().decode("utf-8-sig")))
    return RevertPlan(config_dir=base, migration=migration, files=tuple(files), blockers=tuple(blockers))


def revert_last(
    config_dir: str | Path,
    *,
    write: bool = False,
    force: bool = False,
    moment: datetime | None = None,
) -> ApplyResult:
    """Restore the last migration's backups."""
    base = Path(config_dir)
    plan = build_revert_plan(base)
    if plan.migration is None:
        return ApplyResult(status="nothing_to_do", reason="; ".join(plan.blockers))
    if plan.blockers and not force:
        return ApplyResult(status="refused", reason="; ".join(plan.blockers))
    if not write:
        return ApplyResult(status="dry_run", reason="pass --write to restore the backup")

    migration = plan.migration
    backup_root = base / migration.backup
    originals = {
        relative: (base / relative).read_bytes()
        for relative, _, _ in plan.files
        if (base / relative).is_file()
    }
    if originals:
        create_backup(
            base,
            originals,
            reason="revert",
            from_mode=migration.to_mode,
            to_mode=migration.from_mode,
            moment=moment,
        )

    restored: list[str] = []
    for relative, _, _ in plan.files:
        data = (backup_root / "files" / relative).read_bytes()
        _atomic_write(base / relative, data)
        restored.append(relative)

    state = load_state(base)
    for entry in state.migrations:
        if entry.id == migration.id:
            entry.reverted_at = (moment or datetime.now(timezone.utc)).isoformat().replace("+00:00", "Z")
    state.current = migration.from_mode
    save_state(base, state)

    return ApplyResult(status="written", written=tuple(restored), migration_id=migration.id, reason="reverted")
