"""Undoing a migration, and refusing when it would discard a newer edit."""

from __future__ import annotations

import json

from seasonflip.plan import apply_plan, build_plan, build_revert_plan, revert_last
from seasonflip.state import load_state


def _migrate(config):
    result = apply_plan(build_plan(config, "winter"), write=True)
    assert result.status == "written"
    return result


def test_a_revert_dry_run_changes_nothing(summer_config):
    _migrate(summer_config)
    migrated = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    result = revert_last(summer_config, write=False)
    assert result.status == "dry_run"
    assert (summer_config / "TestServer_SampleN.N.json").read_bytes() == migrated


def test_a_revert_restores_the_original_bytes(summer_config):
    original = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    _migrate(summer_config)
    result = revert_last(summer_config, write=True)
    assert result.status == "written"
    assert (summer_config / "TestServer_SampleN.N.json").read_bytes() == original
    assert load_state(summer_config).current == "summer"
    assert load_state(summer_config).migrations[0].reverted_at is not None


def test_a_revert_backs_up_what_it_replaced(summer_config):
    _migrate(summer_config)
    migrated = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    revert_last(summer_config, write=True)
    backups = sorted((summer_config / ".seasonflip" / "backups").iterdir())
    assert len(backups) == 2
    manifest = json.loads((backups[-1] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["reason"] == "revert"
    assert (backups[-1] / "files" / "TestServer_SampleN.N.json").read_bytes() == migrated


def test_a_revert_without_a_migration_says_so(summer_config):
    result = revert_last(summer_config, write=True)
    assert result.status == "nothing_to_do"
    assert "nothing to revert" in result.reason


def test_a_revert_twice_says_there_is_nothing_open(summer_config):
    _migrate(summer_config)
    assert revert_last(summer_config, write=True).status == "written"
    assert revert_last(summer_config, write=True).status == "nothing_to_do"


def test_a_hand_edit_after_the_migration_blocks_the_revert(summer_config):
    _migrate(summer_config)
    path = summer_config / "TestServer_SampleN.N.json"
    edited = json.loads(path.read_text(encoding="utf-8"))
    edited["Training Area"]["Radius"] = 50
    path.write_text(json.dumps(edited, indent=2) + "\n", encoding="utf-8")

    plan = build_revert_plan(summer_config)
    assert plan.blockers
    assert "changed since the migration" in plan.blockers[0]
    result = revert_last(summer_config, write=True)
    assert result.status == "refused"
    assert json.loads(path.read_text(encoding="utf-8"))["Training Area"]["Radius"] == 50


def test_force_restores_over_a_hand_edit(summer_config):
    original = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    _migrate(summer_config)
    path = summer_config / "TestServer_SampleN.N.json"
    path.write_text("{\n  \"Training Area\": {\"Radius\": 50}\n}\n", encoding="utf-8")
    result = revert_last(summer_config, write=True, force=True)
    assert result.status == "written"
    assert path.read_bytes() == original


def test_a_revert_then_a_migration_again_is_allowed(summer_config):
    _migrate(summer_config)
    assert revert_last(summer_config, write=True).status == "written"
    result = apply_plan(build_plan(summer_config, "winter"), write=True)
    assert result.status == "written"
    assert load_state(summer_config).current == "winter"
    assert len(load_state(summer_config).migrations) == 2


def test_the_revert_plan_shows_a_diff(summer_config):
    _migrate(summer_config)
    plan = build_revert_plan(summer_config)
    assert plan.diffs
    assert "-" in plan.diffs[0] and "+" in plan.diffs[0]
