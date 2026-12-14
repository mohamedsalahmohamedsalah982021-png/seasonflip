"""Guessing a profile's season from the plugin's own fixed times."""

from __future__ import annotations

from conftest import block, make_config, profile_document

from seasonflip.plan import build_plan
from seasonflip.season_detect import MIN_EVIDENCE, guess_season, time_values

SUMMER_SHAPED = [block((79, 80), "23:55", "23:59"), block((79, 80), "01:48", "01:53")]
WINTER_SHAPED = [block((80, 81), "22:55", "22:59"), block((80, 81), "00:48", "00:53")]


def test_a_summer_profile_is_recognised():
    guess = guess_season([profile_document("Grind-N.txt", SUMMER_SHAPED)])
    assert guess.season == "summer"
    assert guess.summer_hits >= MIN_EVIDENCE and guess.winter_hits == 0


def test_a_winter_profile_is_recognised():
    guess = guess_season([profile_document("Grind-N.txt", WINTER_SHAPED)])
    assert guess.season == "winter"
    assert guess.winter_hits >= MIN_EVIDENCE and guess.summer_hits == 0


def test_one_matching_value_is_not_enough():
    guess = guess_season([profile_document("Grind-N.txt", [block((79,), "23:55", "23:59")])])
    assert guess.season is None
    assert guess.summer_hits == 1


def test_values_from_both_seasons_mean_unknown():
    guess = guess_season([profile_document("Grind-N.txt", SUMMER_SHAPED + WINTER_SHAPED)])
    assert guess.season is None


def test_time_values_reads_both_slots_and_ignores_other_entries():
    document = {
        "Conditions": [
            {
                "Enabled": True,
                "if": [{"if": 47, "op": 3, "value_1": "01:00", "value_2": "02:00"}, {"if": 79, "op": 2}],
                "then": [],
            }
        ]
    }
    assert time_values(document) == ["01:00", "02:00"]


def test_a_winter_shaped_config_is_not_migrated_to_winter(tmp_path):
    config = make_config(
        tmp_path / "config",
        {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", WINTER_SHAPED)},
        mode=None,
    )
    plan = build_plan(config, "winter")
    assert plan.detected_season == "winter"
    assert plan.blockers
    assert "already look like winter" in plan.blockers[0]
    assert "--to summer" in plan.blockers[0]


def test_the_same_config_migrates_to_summer_without_a_blocker(tmp_path):
    config = make_config(
        tmp_path / "config",
        {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", WINTER_SHAPED)},
        mode=None,
    )
    plan = build_plan(config, "summer")
    assert plan.detected_season == "winter"
    assert plan.blockers == ()
    assert plan.has_work is True


def test_a_summer_shaped_config_migrates_to_winter(tmp_path):
    config = make_config(
        tmp_path / "config",
        {"TestServer_Alpha.N.json": profile_document("Grind-N.txt", SUMMER_SHAPED)},
        mode=None,
    )
    plan = build_plan(config, "winter")
    assert plan.detected_season == "summer"
    assert plan.blockers == ()


def test_force_gets_past_a_detected_season(summer_config):
    from seasonflip.plan import apply_plan

    plan = build_plan(summer_config, "winter")
    assert plan.blockers == ()
    result = apply_plan(plan, write=True)
    assert result.status == "written"
