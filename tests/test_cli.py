"""The command line: what it prints and the exit code it leaves behind."""

from __future__ import annotations

import json

from seasonflip.cli import main


def test_version(capsys):
    try:
        main(["--version"])
    except SystemExit as exit_code:
        assert exit_code.code == 0
    assert "seasonflip" in capsys.readouterr().out


def test_plan_prints_a_per_character_summary(summer_config, capsys):
    assert main(["plan", "--config", str(summer_config), "--to", "winter"]) == 0
    out = capsys.readouterr().out
    assert "seasonflip plan  summer -> winter" in out
    assert "TestServer/SampleN (N)" in out
    assert "TestServer/SampleN (Job)" in out
    assert "day  79 -> 78  (Friday)" in out
    assert "Nothing written." in out


def test_plan_json_is_machine_readable(summer_config, capsys):
    assert main(["plan", "--config", str(summer_config), "--to", "winter", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["from"] == "summer"
    assert payload["to"] == "winter"
    assert payload["summary"]["files_changed"] == 2
    assert payload["summary"]["day_changes"] == 6
    assert payload["files"][0]["diff"]


def test_plan_diff_flag_prints_the_unified_diff(summer_config, capsys):
    assert main(["plan", "--config", str(summer_config), "--to", "winter", "--diff"]) == 0
    out = capsys.readouterr().out
    assert "--- diff TestServer_SampleN.N.json" in out
    assert "@@" in out


def test_apply_without_write_refuses_and_changes_nothing(summer_config, capsys):
    before = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    assert main(["apply", "--config", str(summer_config), "--to", "winter"]) == 2
    out = capsys.readouterr().out
    assert "pass --write" in out
    assert (summer_config / "TestServer_SampleN.N.json").read_bytes() == before


def test_apply_write_writes_and_reports_the_backup(summer_config, capsys):
    assert main(["apply", "--config", str(summer_config), "--to", "winter", "--write"]) == 0
    out = capsys.readouterr().out
    assert "Wrote 2 file(s)." in out
    assert "backup: .seasonflip/backups/" in out
    assert "seasonflip revert" in out


def test_status_reports_the_recorded_season(summer_config, capsys):
    main(["apply", "--config", str(summer_config), "--to", "winter", "--write"])
    capsys.readouterr()
    assert main(["status", "--config", str(summer_config)]) == 0
    out = capsys.readouterr().out
    assert "recorded season: winter" in out
    assert "summer -> winter" in out


def test_a_second_apply_is_refused(summer_config, capsys):
    main(["apply", "--config", str(summer_config), "--to", "winter", "--write"])
    capsys.readouterr()
    assert main(["apply", "--config", str(summer_config), "--to", "winter", "--write"]) == 2
    assert "already migrated" in capsys.readouterr().out


def test_revert_needs_the_flag_too(summer_config, capsys):
    main(["apply", "--config", str(summer_config), "--to", "winter", "--write"])
    capsys.readouterr()
    assert main(["revert", "--config", str(summer_config)]) == 2
    assert "pass --write" in capsys.readouterr().out


def test_revert_write_restores_and_exits_clean(summer_config, capsys):
    original = (summer_config / "TestServer_SampleN.N.json").read_bytes()
    main(["apply", "--config", str(summer_config), "--to", "winter", "--write"])
    capsys.readouterr()
    assert main(["revert", "--config", str(summer_config), "--write"]) == 0
    out = capsys.readouterr().out
    assert "restored 2 file(s)" in out
    assert (summer_config / "TestServer_SampleN.N.json").read_bytes() == original


def test_revert_without_a_migration_exits_refused(summer_config, capsys):
    assert main(["revert", "--config", str(summer_config), "--write"]) == 2
    assert "nothing to revert" in capsys.readouterr().out


def test_a_missing_directory_is_an_error(tmp_path, capsys):
    assert main(["plan", "--config", str(tmp_path / "nope"), "--to", "winter"]) == 1
    assert "seasonflip:" in capsys.readouterr().err


def test_only_narrows_the_run(two_characters, capsys):
    assert main(["plan", "--config", str(two_characters), "--to", "winter", "--only", "Beta"]) == 0
    out = capsys.readouterr().out
    assert "Isis/Beta (N)" in out
    assert "TestServer/Alpha" not in out
