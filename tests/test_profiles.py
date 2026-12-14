"""Reading profile files without losing their shape."""

from __future__ import annotations

import json

import pytest
from conftest import block, profile_document, write_json

from seasonflip.profiles import detect_indent, discover_profiles, dump_document, split_stem


def test_split_stem_splits_server_and_character():
    assert split_stem("TestServer_SampleN") == ("TestServer", "SampleN")
    assert split_stem("TestServer_My_Char") == ("TestServer", "My_Char")


def test_the_profile_kinds_that_are_discovered(summer_config):
    write_json(summer_config / "TestServer_SampleN.J.json", profile_document("Grind-N.txt", []))
    write_json(summer_config / "TestServer_SampleN.AutoStyria.json", profile_document("Grind-N.txt", []))
    write_json(summer_config / "TestServer_SampleN.Lamp.json", profile_document("Script 126.txt", []))
    write_json(summer_config / "TestServer_SampleN.Exit.json", profile_document("Grind-N.txt", []))
    write_json(summer_config / "AutoStyria_JobSchedule.json", {"enabled": True})
    profiles = discover_profiles(summer_config)
    assert [(profile.relative, profile.kind) for profile in profiles] == [
        ("TestServer_SampleN.AutoStyria.json", "AutoStriya"),
        ("TestServer_SampleN.J.json", "Job"),
        ("TestServer_SampleN.Job.json", "Job"),
        ("TestServer_SampleN.N.json", "N"),
    ]


def test_the_generated_lamp_and_exit_profiles_are_left_out(tmp_path):
    write_json(tmp_path / "TestServer_Alpha.Lamp.json", profile_document("Script 126.txt", []))
    write_json(tmp_path / "TestServer_Alpha.Exit.json", profile_document("Grind-N.txt", []))
    assert discover_profiles(tmp_path) == []


def test_a_profile_records_server_character_and_label(summer_config):
    profile = next(item for item in discover_profiles(summer_config) if item.kind == "N")
    assert (profile.server, profile.character) == ("TestServer", "SampleN")
    assert profile.label == "TestServer/SampleN"
    assert profile.character_label == "TestServer/SampleN (N)"


def test_a_broken_profile_stops_the_read(tmp_path):
    (tmp_path / "TestServer_Broken.N.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="TestServer_Broken.N.json"):
        discover_profiles(tmp_path)


def test_a_missing_directory_is_an_error(tmp_path):
    with pytest.raises(NotADirectoryError):
        discover_profiles(tmp_path / "nope")


def test_indent_is_detected():
    assert detect_indent('{\n    "a": 1\n}\n') == 4
    assert detect_indent('{\n\t"a": 1\n}\n') == "\t"
    assert detect_indent('{"a": 1}') is None


def test_reading_and_dumping_keeps_indent_and_newline(tmp_path):
    document = profile_document("Grind-N.txt", [block((79,), "00:00", "00:40")])
    path = tmp_path / "TestServer_Four.N.json"
    path.write_text(json.dumps(document, indent=4) + "\n", encoding="utf-8")
    profile = discover_profiles(tmp_path)[0]
    assert profile.indent == 4
    assert profile.trailing_newline is True
    assert dump_document(profile.document, indent=profile.indent) == path.read_text(encoding="utf-8")


def test_a_byte_order_mark_is_kept(tmp_path):
    document = profile_document("Grind-N.txt", [])
    path = tmp_path / "TestServer_Bom.N.json"
    path.write_bytes(b"\xef\xbb\xbf" + (json.dumps(document, indent=2) + "\n").encode("utf-8"))
    profile = discover_profiles(tmp_path)[0]
    assert profile.had_bom is True
    assert profile.text.startswith("{")
    rebuilt = dump_document(profile.document, indent=profile.indent, bom=profile.had_bom)
    assert rebuilt.encode("utf-8") == path.read_bytes()


def test_a_file_without_a_final_newline_keeps_that(tmp_path):
    document = profile_document("Grind-N.txt", [])
    path = tmp_path / "TestServer_NoNl.N.json"
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    profile = discover_profiles(tmp_path)[0]
    assert profile.trailing_newline is False
    assert not dump_document(profile.document, indent=profile.indent, trailing_newline=False).endswith("\n")
