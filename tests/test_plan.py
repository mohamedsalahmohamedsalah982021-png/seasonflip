"""Planning a migration: what it would change, and what it refuses to touch."""

from __future__ import annotations

import pytest
from conftest import block, make_config, profile_document

from seasonflip.plan import MODE_FILE, build_plan
from seasonflip.state import Migration, State, load_state, save_state


def test_a_summer_config_plans_a_winter_migration(summer_config):
    plan = build_plan(summer_config, "winter")
    assert plan.from_mode == "summer"
    assert len(plan.files) == 2
    assert len(plan.changed_files) == 2
    assert len(plan.characters) == 2  # TestServer/SampleN (N) and (Job)
    assert plan.has_work is True
    assert len(plan.changes) == 12


def test_planning_writes_nothing(summer_config):
    before = {path.name: path.read_bytes() for path in summer_config.iterdir()}
    build_plan(summer_config, "winter")
    after = {path.name: path.read_bytes() for path in summer_config.iterdir()}
    assert before == after
    assert not (summer_config / ".seasonflip").exists()


def test_every_change_is_reported_per_file(summer_config):
    plan = build_plan(summer_config, "winter")
    n_side = next(file for file in plan.files if file.profile.kind == "N")
    assert n_side.blocks == 2
    assert len(n_side.day_changes) == 4
    assert len(n_side.time_changes) == 4


def test_a_config_already_migrated_is_blocked(summer_config):
    state = State(current="winter")
    state.migrations.append(
        Migration(id="abc", from_mode="summer", to_mode="winter", at="2026-12-14T05:00:00Z", backup="backups/x")
    )
    save_state(summer_config, state)
    plan = build_plan(summer_config, "winter")
    assert plan.blockers
    assert "already migrated" in plan.blockers[0]


def test_an_explicit_from_that_disagrees_is_blocked(summer_config):
    save_state(summer_config, State(current="winter"))
    plan = build_plan(summer_config, "winter", "summer")
    assert "you asked to migrate from summer" in plan.blockers[0]


def test_only_limits_the_plan_to_matching_profiles(two_characters):
    plan = build_plan(two_characters, "winter", only=("Isis",))
    assert [file.profile.relative for file in plan.files] == ["Isis_Beta.N.json"]
    assert plan.characters == ("Isis/Beta (N)",)


def test_only_that_matches_nothing_is_a_blocker(two_characters):
    plan = build_plan(two_characters, "winter", only=("Nobody",))
    assert plan.blockers
    assert "--only" in plan.blockers[0]


def test_a_directory_without_profiles_is_a_blocker(tmp_path):
    plan = build_plan(tmp_path, "winter")
    assert plan.blockers
    assert "no .N.json or .Job.json" in plan.blockers[0]


def test_the_schedule_mode_file_is_reported_but_not_changed(summer_config):
    plan = build_plan(summer_config, "winter")
    assert any("AutoParty_ScheduleMode.txt says summer" in note for note in plan.notes)
    assert (summer_config / MODE_FILE).read_text(encoding="utf-8").strip() == "summer"


def test_a_matching_mode_file_raises_no_note(tmp_path):
    config = make_config(
        tmp_path / "config",
        {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", [block((78,), "22:55", "23:35")])},
        mode="winter",
    )
    plan = build_plan(config, "winter")
    assert plan.notes == ()


def test_an_auto_dst_mode_file_is_reported(tmp_path):
    config = make_config(
        tmp_path / "config",
        {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", [block((79,), "00:00", "00:40")])},
        mode="auto_dst",
    )
    assert any("follows Egypt DST" in note for note in build_plan(config, "winter").notes)


def test_a_profile_without_conditions_is_noted_not_changed(tmp_path):
    config = make_config(tmp_path / "config", {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", [])})
    plan = build_plan(config, "winter")
    assert plan.has_work is False
    assert any("no condition blocks" in note for note in plan.notes)


def test_unknown_seasons_are_rejected(summer_config):
    with pytest.raises(ValueError):
        build_plan(summer_config, "autumn")
    with pytest.raises(ValueError):
        build_plan(summer_config, "winter", "autumn")
    with pytest.raises(ValueError):
        build_plan(summer_config, "winter", "winter")


def test_the_recorded_season_is_carried_on_the_plan(summer_config):
    save_state(summer_config, State(current="summer"))
    assert build_plan(summer_config, "winter").recorded_season == "summer"
    assert load_state(summer_config).current == "summer"


def test_a_config_restored_by_a_revert_is_not_migrated_to_the_same_season(summer_config):
    from seasonflip.plan import apply_plan, revert_last

    apply_plan(build_plan(summer_config, "winter"), write=True)
    revert_last(summer_config, write=True)
    plan = build_plan(summer_config, "summer")
    assert plan.blockers
    assert "already in summer" in plan.blockers[0]
    assert "was reverted" in plan.blockers[0]


def test_the_generated_autostyria_profile_is_migrated_too(tmp_path):
    """The plugin's own season rewriter touches .AutoStyria.json, so this does."""
    config = make_config(
        tmp_path / "config",
        {
            "TestServer_Alpha.N.json": profile_document("Grind-N.txt", [block((79, 80), "00:00", "00:40")]),
            "TestServer_Alpha.AutoStyria.json": profile_document("Grind-N.txt", [block((79, 80), "23:55", "00:35")]),
        },
    )
    plan = build_plan(config, "winter")
    kinds = {file.profile.relative: file.profile.kind for file in plan.files}
    assert kinds["TestServer_Alpha.AutoStyria.json"] == "AutoStyria"
    generated = next(file for file in plan.files if file.profile.kind == "AutoStyria")
    assert generated.changed is True
    assert len(generated.day_changes) == 2
    assert len(generated.time_changes) == 2
    assert generated.profile.character_label == "TestServer/Alpha (AutoStyria)"
