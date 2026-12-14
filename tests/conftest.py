"""Shared builders: synthetic phBot config directories, made from literals."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

GOLDEN = Path(__file__).parent / "golden"


def day(day_id: int) -> dict:
    return {"if": day_id, "op": 2, "value_1": "", "value_2": ""}


def time(hm: str, op: int) -> dict:
    return {"if": 47, "op": op, "value_1": hm, "value_2": ""}


def block(days: tuple[int, ...], start: str, end: str, action: str = "autostyria_register") -> dict:
    return {
        "Enabled": True,
        "if": [day(item) for item in days] + [time(start, 1), time(end, 4)],
        "then": [{"then": 17, "value": action, "value_2": ""}],
    }


def profile_document(script: str, conditions: list[dict]) -> dict:
    return {
        "Loop": {"DontWalkAround": True, "Script": {script: {"Enabled": True, "Path": script}}},
        "Training Area": {"Radius": 35},
        "Town": {"ContinueTownScripts": True},
        "Conditions": conditions,
    }


def write_json(path: Path, document: dict, *, indent: object = 2, newline: bool = True) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(document, ensure_ascii=False, indent=indent)
    path.write_text(text + ("\n" if newline else ""), encoding="utf-8")
    return path


def make_config(root: Path, profiles: dict[str, dict], *, mode: str | None = "summer") -> Path:
    """Build a config directory: file name -> document."""
    root.mkdir(parents=True, exist_ok=True)
    if mode is not None:
        (root / "AutoParty_ScheduleMode.txt").write_text(mode + "\n", encoding="utf-8")
    for name, document in profiles.items():
        write_json(root / name, document)
    return root


@pytest.fixture()
def summer_config(tmp_path: Path) -> Path:
    """One character with an N and a Job profile, in summer form."""
    return make_config(
        tmp_path / "config",
        {
            "TestServer_SampleN.N.json": profile_document(
                "Grind-N.txt",
                [
                    block((79, 80), "23:55", "00:35", "autostyria_prepare"),
                    block((79, 80), "00:00", "00:40", "autostyria_register"),
                ],
            ),
            "TestServer_SampleN.Job.json": profile_document(
                "Grind-Job.txt", [block((81, 75), "22:00", "22:10", "job_switch")]
            ),
        },
    )


@pytest.fixture()
def two_characters(tmp_path: Path) -> Path:
    return make_config(
        tmp_path / "config",
        {
            "TestServer_Alpha.N.json": profile_document("Grind-N.txt", [block((79, 80), "00:00", "00:40")]),
            "TestServer_Alpha.Job.json": profile_document("Grind-Job.txt", [block((81, 75), "22:00", "22:10")]),
            "Isis_Beta.N.json": profile_document("Grind-N.txt", [block((80, 81), "00:00", "00:40")]),
        },
    )
