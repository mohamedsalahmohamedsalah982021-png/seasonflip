"""Golden files: a summer tree migrates to the recorded winter tree, and back."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from conftest import GOLDEN

from seasonflip.plan import apply_plan, build_plan
from seasonflip.state import load_state

NAMES = ("TestServer_SampleN.N.json", "TestServer_SampleN.Job.json")


def _copy(source: Path, target: Path) -> Path:
    target.mkdir(parents=True, exist_ok=True)
    for name in NAMES:
        shutil.copy(source / name, target / name)
    return target


@pytest.mark.parametrize("name", NAMES)
def test_summer_migrates_to_the_winter_golden(tmp_path, name):
    config = _copy(GOLDEN / "summer", tmp_path / "config")
    plan = build_plan(config, "winter")
    file = next(item for item in plan.files if item.profile.relative == name)
    expected = (GOLDEN / "winter" / name).read_text(encoding="utf-8")
    assert file.text_after == expected


@pytest.mark.parametrize("name", NAMES)
def test_winter_migrates_back_to_the_summer_golden(tmp_path, name):
    config = _copy(GOLDEN / "winter", tmp_path / "config")
    plan = build_plan(config, "summer")
    file = next(item for item in plan.files if item.profile.relative == name)
    expected = (GOLDEN / "summer" / name).read_text(encoding="utf-8")
    assert file.text_after == expected


def test_a_full_round_trip_through_disk_returns_the_original_bytes(tmp_path):
    config = _copy(GOLDEN / "summer", tmp_path / "config")
    original = {name: (config / name).read_bytes() for name in NAMES}

    assert apply_plan(build_plan(config, "winter"), write=True).status == "written"
    assert (config / NAMES[0]).read_bytes() != original[NAMES[0]]

    from seasonflip.plan import revert_last

    assert revert_last(config, write=True).status == "written"
    assert {name: (config / name).read_bytes() for name in NAMES} == original
    assert load_state(config).current == "summer"


def test_the_golden_pair_differs_only_where_it_should(tmp_path):
    """The two golden trees hold the same weekdays, one season apart."""
    summer = (GOLDEN / "summer" / NAMES[0]).read_text(encoding="utf-8")
    winter = (GOLDEN / "winter" / NAMES[0]).read_text(encoding="utf-8")
    assert summer != winter
    assert '"if": 79' in summer and '"if": 78' in winter
    assert '"value_1": "23:55"' in summer and '"value_1": "22:55"' in winter
