"""Finding condition blocks and moving them between seasons."""

from __future__ import annotations

import copy

from conftest import block, day, profile_document, time

from seasonflip.conditions import count_blocks, is_condition_block, iter_blocks, transform_document


def test_a_block_is_recognised_by_its_shape():
    assert is_condition_block(block((79,), "00:00", "00:40"))
    assert not is_condition_block({"Loop": {}})
    assert not is_condition_block({"if": [], "then": []})
    assert not is_condition_block({"if": [{"if": 79}], "then": []})  # no op: not an entry
    assert not is_condition_block([])


def test_blocks_are_found_under_any_key_and_at_any_depth():
    document = {
        "Conditions": [block((79,), "00:00", "00:40")],
        "Nested": {"Deeper": {"Conditions": [block((80,), "01:00", "01:40")]}},
        "Loop": {"DontWalkAround": True},
    }
    paths = [path for path, _ in iter_blocks(document)]
    assert paths == ["Conditions[0]", "Nested.Deeper.Conditions[0]"]
    assert count_blocks(document) == 2


def test_a_document_without_conditions_has_no_blocks():
    assert count_blocks(profile_document("Grind-N.txt", [])) == 0


def test_winter_migration_moves_days_and_times():
    document = profile_document("Grind-N.txt", [block((79, 80), "23:55", "00:35")])
    transform = transform_document(document, "winter")
    entries = transform.document["Conditions"][0]["if"]
    assert [entry["if"] for entry in entries] == [78, 79, 47, 47]
    assert entries[2]["value_1"] == "22:55"
    assert entries[3]["value_1"] == "23:35"


def test_summer_migration_moves_the_other_way():
    document = profile_document("Grind-N.txt", [block((78, 79), "22:55", "23:35")])
    transform = transform_document(document, "summer")
    entries = transform.document["Conditions"][0]["if"]
    assert [entry["if"] for entry in entries] == [79, 80, 47, 47]
    assert entries[2]["value_1"] == "23:55"
    assert entries[3]["value_1"] == "00:35"


def test_the_input_document_is_never_modified():
    document = profile_document("Grind-N.txt", [block((79,), "23:55", "00:35")])
    untouched = copy.deepcopy(document)
    transform_document(document, "winter")
    assert document == untouched


def test_a_second_value_is_shifted_when_it_is_a_time():
    document = {
        "Conditions": [
            {"Enabled": True, "if": [{"if": 47, "op": 3, "value_1": "01:00", "value_2": "02:00"}], "then": []}
        ]
    }
    transform = transform_document(document, "winter")
    entry = transform.document["Conditions"][0]["if"][0]
    assert (entry["value_1"], entry["value_2"]) == ("00:00", "01:00")


def test_a_day_id_with_another_op_is_left_alone_and_reported():
    odd = {"if": 76, "op": 5, "value_1": "x", "value_2": ""}
    document = {"Conditions": [{"Enabled": True, "if": [odd], "then": []}]}
    transform = transform_document(document, "winter")
    assert transform.document["Conditions"][0]["if"][0]["if"] == 76
    assert transform.changes == ()
    assert "op 5" in transform.warnings[0]


def test_entries_that_are_neither_days_nor_times_are_untouched():
    document = {
        "Conditions": [
            {
                "Enabled": True,
                "if": [
                    {"if": 12, "op": 1, "value_1": "22:00", "value_2": ""},
                    {"if": "47", "op": 1, "value_1": "22:00"},
                ],
                "then": [],
            }
        ]
    }
    transform = transform_document(document, "winter")
    assert transform.changes == ()
    assert transform.document["Conditions"][0]["if"][0]["value_1"] == "22:00"


def test_a_block_with_only_times_still_moves():
    document = {"Conditions": [{"Enabled": False, "if": [time("01:00", 1), time("02:00", 4)], "then": []}]}
    transform = transform_document(document, "winter")
    assert [entry["value_1"] for entry in transform.document["Conditions"][0]["if"]] == ["00:00", "01:00"]
    assert len(transform.changes) == 2


def test_a_disabled_block_is_migrated_too():
    document = {"Conditions": [{"Enabled": False, "if": [day(79), time("01:00", 1)], "then": []}]}
    transform = transform_document(document, "winter")
    assert transform.document["Conditions"][0]["if"][0]["if"] == 78
    assert transform.document["Conditions"][0]["Enabled"] is False


def test_actions_are_kept_as_they_are():
    document = {"Conditions": [block((79,), "00:00", "00:40", "custom_action")]}
    transform = transform_document(document, "winter")
    assert transform.document["Conditions"][0]["then"] == [{"then": 17, "value": "custom_action", "value_2": ""}]


def test_changes_carry_a_readable_path_and_the_weekday():
    document = {"Conditions": [block((79,), "23:55", "00:35")]}
    transform = transform_document(document, "winter")
    first = transform.changes[0]
    assert first.path == "Conditions[0].if[0]"
    assert (first.kind, first.before, first.after, first.note) == ("day", 79, 78, "Friday")
    assert transform.changes[1].path == "Conditions[0].if[1].value_1"
    assert transform.changes[1].kind == "time"


def test_day_ids_are_left_alone_when_the_block_has_no_time_condition():
    """The plugin only remaps a day id inside a block that also carries a time."""
    document = {"Conditions": [{"Enabled": True, "if": [day(79), day(80)], "then": []}]}
    transform = transform_document(document, "winter")
    assert [entry["if"] for entry in transform.document["Conditions"][0]["if"]] == [79, 80]
    assert transform.changes == ()
    assert "no time condition" in transform.warnings[0]


def test_a_block_with_a_time_condition_still_remaps_its_days():
    document = {"Conditions": [{"Enabled": True, "if": [day(79), time("00:00", 1)], "then": []}]}
    transform = transform_document(document, "winter")
    assert transform.document["Conditions"][0]["if"][0]["if"] == 78
