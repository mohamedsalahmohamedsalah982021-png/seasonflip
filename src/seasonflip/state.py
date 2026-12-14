"""What seasonflip has done to a config directory, so it can be undone.

`.seasonflip/state.json` records the season the tool last put the profiles in
and one entry per migration: where the backup lives, and a SHA-256 of every
file before and after. `revert` uses that to restore the exact bytes it
replaced, and refuses when a file changed after the migration, so a hand edit
made since is never overwritten silently.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from . import SCHEMA_VERSION

__all__ = [
    "STATE_DIR",
    "STATE_FILE",
    "Migration",
    "State",
    "file_sha256",
    "load_state",
    "save_state",
    "state_dir",
]

STATE_DIR = ".seasonflip"
STATE_FILE = "state.json"


def state_dir(config_dir: str | Path) -> Path:
    return Path(config_dir) / STATE_DIR


def file_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(slots=True)
class Migration:
    """One applied migration."""

    id: str
    from_mode: str
    to_mode: str
    at: str
    backup: str
    files: list[dict] = field(default_factory=list)
    reverted_at: str | None = None

    @classmethod
    def from_dict(cls, data: dict) -> Migration:
        return cls(
            id=str(data.get("id", "")),
            from_mode=str(data.get("from", "")),
            to_mode=str(data.get("to", "")),
            at=str(data.get("at", "")),
            backup=str(data.get("backup", "")),
            files=list(data.get("files") or []),
            reverted_at=data.get("reverted_at"),
        )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "from": self.from_mode,
            "to": self.to_mode,
            "at": self.at,
            "backup": self.backup,
            "files": self.files,
            "reverted_at": self.reverted_at,
        }

    @property
    def open(self) -> bool:
        return self.reverted_at is None


@dataclass(slots=True)
class State:
    """The recorded history of a config directory."""

    schema: int = SCHEMA_VERSION
    current: str | None = None
    migrations: list[Migration] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict) -> State:
        return cls(
            schema=int(data.get("schema", SCHEMA_VERSION)),
            current=data.get("current") or None,
            migrations=[Migration.from_dict(item) for item in data.get("migrations") or []],
        )

    def to_dict(self) -> dict:
        return {
            "schema": self.schema,
            "current": self.current,
            "migrations": [migration.to_dict() for migration in self.migrations],
        }

    @property
    def last_open(self) -> Migration | None:
        for migration in reversed(self.migrations):
            if migration.open:
                return migration
        return None

    def push(self, migration: Migration) -> None:
        self.migrations.append(migration)
        self.current = migration.to_mode


def load_state(config_dir: str | Path) -> State:
    """Read the state file, or an empty state when there is none."""
    path = state_dir(config_dir) / STATE_FILE
    if not path.is_file():
        return State()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return State()
    if not isinstance(data, dict):
        return State()
    return State.from_dict(data)


def save_state(config_dir: str | Path, state: State) -> Path:
    """Write the state file atomically."""
    folder = state_dir(config_dir)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / STATE_FILE
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(state.to_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    return path
