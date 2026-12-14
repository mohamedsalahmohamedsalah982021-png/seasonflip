"""Find the profile files a migration covers, and read them without losing their shape.

phBot keeps one JSON profile per character and mode next to the rest of the
config: `<Server>_<Char>.N.json`, `<Server>_<Char>.Job.json` (older builds wrote
`<Server>_<Char>.J.json` for the same thing), and `<Server>_<Char>.AutoStyria.json`,
the profile the plugin generates for a Striya session. All three carry condition
blocks that a season change has to move, so all three are migrated.

`<Server>_<Char>.Lamp.json` and `<Server>_<Char>.Exit.json` are generated profiles
too, but they carry no season-managed conditions and are left alone.

Reading keeps what a plain `json.load` / `json.dump` round trip would throw
away - the byte-order mark, the indentation and whether the file ended in a
newline - so a migration's diff shows the condition changes and not a
reformatting of the whole file.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

__all__ = [
    "KIND_AUTOSTYRIA",
    "KIND_JOB",
    "KIND_N",
    "ProfileFile",
    "discover_profiles",
    "dump_document",
    "detect_indent",
    "split_stem",
]

KIND_N = "N"
KIND_JOB = "Job"
KIND_AUTOSTYRIA = "AutoStyria"

#: Longest suffix first, so `.Job.json` is not read as `.J.json`.
SUFFIXES: tuple[tuple[str, str], ...] = (
    (".N.json", KIND_N),
    (".Job.json", KIND_JOB),
    (".J.json", KIND_JOB),
    (".AutoStyria.json", KIND_AUTOSTYRIA),
)


@dataclass(frozen=True, slots=True)
class ProfileFile:
    """One profile file on disk, as read."""

    path: Path
    relative: str
    server: str
    character: str
    kind: str
    text: str
    document: dict = field(default_factory=dict)
    indent: object = 2
    trailing_newline: bool = True
    had_bom: bool = False

    @property
    def label(self) -> str:
        return f"{self.server}/{self.character}"

    @property
    def character_label(self) -> str:
        return f"{self.server}/{self.character} ({self.kind})"


def split_stem(stem: str) -> tuple[str, str]:
    """Split `<Server>_<Char>` into its two halves."""
    server, _, character = stem.partition("_")
    return server, character


def detect_indent(text: str) -> object:
    """The indentation the file was written with: a space count, "\\t", or None."""
    for line in text.splitlines():
        stripped = line.lstrip(" \t")
        if not stripped or stripped == line:
            continue
        prefix = line[: len(line) - len(stripped)]
        if "\t" in prefix:
            return "\t"
        return len(prefix)
    return None


def dump_document(
    document: dict,
    *,
    indent: object = 2,
    trailing_newline: bool = True,
    bom: bool = False,
) -> str:
    """Render a document the way the file it came from was rendered."""
    text = json.dumps(document, ensure_ascii=False, indent=indent)
    if trailing_newline:
        text += "\n"
    return ("\ufeff" if bom else "") + text


def _read(path: Path, relative: str, server: str, character: str, kind: str) -> ProfileFile:
    raw = path.read_bytes()
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    document = json.loads(text)
    if not isinstance(document, dict):
        raise ValueError(f"{path.name}: expected a JSON object at the top level")
    return ProfileFile(
        path=path,
        relative=relative,
        server=server,
        character=character,
        kind=kind,
        text=text,
        document=document,
        indent=detect_indent(text),
        trailing_newline=text.endswith("\n"),
        had_bom=had_bom,
    )


def discover_profiles(config_dir: str | Path) -> list[ProfileFile]:
    """Read every N and Job profile in a phBot config directory, sorted by name.

    Raises `ValueError` for a file that is not readable JSON, because a
    migration that silently skips a broken profile is worse than one that stops.
    """
    base = Path(config_dir)
    if not base.is_dir():
        raise NotADirectoryError(f"{base} is not a directory")
    profiles: list[ProfileFile] = []
    for path in sorted(base.glob("*.json")):
        name = path.name
        match = next(((suffix, kind) for suffix, kind in SUFFIXES if name.endswith(suffix)), None)
        if match is None:
            continue
        suffix, kind = match
        server, character = split_stem(name[: -len(suffix)])
        if not server or not character:
            continue
        try:
            profiles.append(_read(path, name, server, character, kind))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ValueError(f"{name}: cannot be read as JSON ({error})") from None
    return profiles
