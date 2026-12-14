"""Writing a migration: the flag, the backup, and the record."""

from __future__ import annotations

import json

from conftest import make_config, profile_document

from seasonflip.plan import apply_plan, build_plan
from seasonflip.state import load_state


def test_without_write_nothing_changes(summer_config):
    plan = build_plan(summer_config, "winter")
    original = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    result = apply_plan(plan, write=False)
    assert result.status == "dry_run"
    assert result.written == ()
    assert (summer_config / "TestServer_SampleN.N.json").read_bytes() == original
    assert not (summer_config / ".seasonflip").exists()


def test_write_changes_the_files_and_records_the_migration(summer_config):
    original = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    result = apply_plan(build_plan(summer_config, "winter"), write=True)

    assert result.status == "written"
    assert result.written == ("TestServer_SampleN.Job.json", "TestServer_SampleN.N.json")

    migrated = json.loads((summer_config / "TestServer_SampleN.N.json").read_text(encoding="utf-8"))
    assert [entry["if"] for entry in migrated["Conditions"][0]["if"]] == [78, 79, 47, 47]
    assert migrated["Conditions"][0]["if"][2]["value_1"] == "22:55"

    state = load_state(summer_config)
    assert state.current == "winter"
    assert len(state.migrations) == 1
    assert state.migrations[0].id == result.migration_id
    assert state.migrations[0].from_mode == "summer"
    assert len(state.migrations[0].files) == 2
    assert original != (summer_config / "TestServer_SampleN.N.json").read_bytes()


def test_the_backup_holds_the_original_bytes(summer_config):
    original = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    result = apply_plan(build_plan(summer_config, "winter"), write=True)
    backup = summer_config / result.backup.relative
    assert (backup / "files" / "TestServer_SampleN.N.json").read_bytes() == original
    manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["from"] == "summer"
    assert manifest["to"] == "winter"
    assert manifest["reason"] == "migration"
    assert len(manifest["files"]) == 2


def test_the_backup_folder_is_timestamped(summer_config):
    from datetime import datetime, timezone

    moment = datetime(2026, 12, 14, 5, 30, 0, tzinfo=timezone.utc)
    result = apply_plan(build_plan(summer_config, "winter"), write=True, moment=moment)
    assert result.backup.relative == ".seasonflip/backups/20261214T053000Z"


def test_two_backups_in_the_same_second_do_not_collide(summer_config):
    from datetime import datetime, timezone

    moment = datetime(2026, 12, 14, 5, 30, 0, tzinfo=timezone.utc)
    first = apply_plan(build_plan(summer_config, "winter"), write=True, moment=moment)
    second = apply_plan(build_plan(summer_config, "summer", "winter", ), write=True, force=True, moment=moment)
    assert first.backup.relative != second.backup.relative
    assert (summer_config / first.backup.relative).is_dir()
    assert (summer_config / second.backup.relative).is_dir()


def test_a_second_migration_in_the_same_direction_is_refused(summer_config):
    apply_plan(build_plan(summer_config, "winter"), write=True)
    after_first = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    result = apply_plan(build_plan(summer_config, "winter"), write=True)
    assert result.status == "refused"
    assert (summer_config / "TestServer_SampleN.N.json").read_bytes() == after_first


def test_force_applies_again(summer_config):
    apply_plan(build_plan(summer_config, "winter"), write=True)
    result = apply_plan(build_plan(summer_config, "winter"), write=True, force=True)
    assert result.status == "written"
    migrated = json.loads((summer_config / "TestServer_SampleN.N.json").read_text(encoding="utf-8"))
    assert migrated["Conditions"][0]["if"][2]["value_1"] == "21:55"  # shifted twice, as asked


def test_a_plan_with_no_work_is_not_applied(tmp_path):
    config = make_config(tmp_path / "config", {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", [])})
    result = apply_plan(build_plan(config, "winter"), write=True)
    assert result.status == "nothing_to_do"
    assert not (config / ".seasonflip" / "backups").exists()


def test_other_keys_and_actions_survive_a_write(summer_config):
    result = apply_plan(build_plan(summer_config, "winter"), write=True)
    assert result.status == "written"
    migrated = json.loads((summer_config / "TestServer_SampleN.Job.json").read_text(encoding="utf-8"))
    assert migrated["Loop"]["Script"]["Grind-Job.txt"]["Enabled"] is True
    assert migrated["Training Area"]["Radius"] == 35
    assert migrated["Conditions"][0]["then"] == [{"then": 17, "value": "job_switch", "value_2": ""}]
