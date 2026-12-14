"""Timestamped backups: the original bytes, a manifest, and nothing else.

A backup is a folder under `.seasonflip/backups/<UTC stamp>/` holding
`files/` with the untouched originals at their config-relative paths and a
`manifest.json` describing what was backed up and why. Backups are never
overwritten and never pruned by the tool.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .state import file_sha256, state_dir

__all__ = ["BACKUP_DIR", "BackupRecord", "create_backup", "utc_stamp"]

BACKUP_DIR = "backups"


@dataclass(frozen=True, slots=True)
class BackupRecord:
    """Where a backup landed and what it holds."""

    directory: Path
    relative: str
    manifest: Path
    files: tuple[str, ...]


def utc_stamp(moment: datetime | None = None) -> str:
    """A sortable UTC stamp such as 20261214T050500Z."""
    return (moment or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")


def _free_directory(root: Path, stamp: str) -> Path:
    candidate = root / stamp
    suffix = 1
    while candidate.exists():
        candidate = root / f"{stamp}-{suffix}"
        suffix += 1
    return candidate


def create_backup(
    config_dir: str | Path,
    payloads: dict[str, bytes],
    *,
    reason: str,
    from_mode: str,
    to_mode: str,
    moment: datetime | None = None,
) -> BackupRecord:
    """Copy `payloads` (config-relative path -> original bytes) into a new backup."""
    base = Path(config_dir)
    root = state_dir(base) / BACKUP_DIR
    root.mkdir(parents=True, exist_ok=True)
    stamp = utc_stamp(moment)
    directory = _free_directory(root, stamp)
    files_dir = directory / "files"
    files_dir.mkdir(parents=True)

    entries = []
    for relative, data in sorted(payloads.items()):
        target = files_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        entries.append({"path": relative, "bytes": len(data), "sha256": file_sha256(data)})

    manifest = {
        "schema": 1,
        "reason": reason,
        "from": from_mode,
        "to": to_mode,
        "at": (moment or datetime.now(timezone.utc)).isoformat().replace("+00:00", "Z"),
        "files": entries,
    }
    manifest_path = directory / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    relative = str(directory.relative_to(base)).replace("\\", "/")
    return BackupRecord(directory=directory, relative=relative, manifest=manifest_path, files=tuple(sorted(payloads)))
