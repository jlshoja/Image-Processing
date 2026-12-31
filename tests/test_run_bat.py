"""Static checks for the run.bat profile-selection menu.

These tests only read files (pathlib paths, no shell), so they run the
same on Windows and elsewhere. They pin the menu contract: the legacy
main menu is preserved, every named profile in the menu really exists
under profiles/, the custom-name validation rejects unsafe names, and
nothing is processed before the explicit Y/N confirmation (the CLI has
no dry-run flag).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAT = (ROOT / "run.bat").read_text(encoding="utf-8").replace("\r\n", "\n")
LINES = BAT.splitlines()

NAMED_PROFILES = ("luxbaz_handbag", "example_shoes", "example_accessories")


def _section(label: str) -> str:
    """Return the batch section starting at ``:label`` up to the next label."""
    start = LINES.index(f":{label}")
    body = []
    for line in LINES[start + 1:]:
        if line.startswith(":"):
            break
        body.append(line)
    return "\n".join(body)


def test_main_menu_is_preserved():
    assert "choice /c 123 " in BAT
    assert "1. Prepare photos for AI" in BAT
    assert "2. Process AI-edited photos" in BAT
    assert "3. Exit" in BAT
    # Invalid/unexpected choice falls back to the menu, never processes.
    assert "goto menu" in _section("menu")
    assert "python" not in _section("menu")


def test_convert_command_and_extra_args_forwarding():
    assert "python -m image_processor convert %*" in _section("convert")
    assert "python -m image_processor process !PROFILE_ARG! %*" in BAT


def test_profile_menu_lists_only_existing_profiles():
    assert "choice /c 123456 " in BAT
    assert "6. Back to main menu" in BAT
    for profile_id in NAMED_PROFILES:
        assert profile_id in _section("profile_menu")
        profile_file = ROOT / "profiles" / f"{profile_id}.json"
        assert profile_file.is_file(), profile_id
        data = json.loads(profile_file.read_text(encoding="utf-8"))
        assert data["profile_id"] == profile_id
        assert f"set \"PROFILE_ARG=--profile {profile_id}\"" in BAT


def test_default_profile_passes_no_profile_flag():
    default = _section("profile_default")
    assert 'set "PROFILE_ARG="' in default
    assert "luxbaz_handbag" in default  # documented CLI default
    assert "--profile" not in default.split("PROFILE_ARG=")[1]


def test_cli_really_accepts_profile_flag_and_has_no_dry_run():
    cli = (ROOT / "image_processor" / "cli.py").read_text(encoding="utf-8")
    assert '"--profile"' in cli
    assert "dry" not in cli.lower()
    assert "dry" not in BAT.lower()  # menu must not invent a preview flag


def test_custom_profile_name_validation():
    custom = _section("custom_profile")
    assert 'if "!PROFILE!"=="" goto custom_invalid' in custom
    match = re.search(r'findstr /r /x "([^"]+)"', custom)
    assert match, "custom name must be validated with findstr"
    pattern = re.compile(match.group(1))
    for valid in ("my_store", "store-2", "ABC123", "a"):
        assert pattern.fullmatch(valid), valid
    for invalid in ("a b", "a/b", "a\\b", "a.b", "../x", "a&b", "a|b", "a:b"):
        assert not pattern.fullmatch(invalid), invalid
    # A well-formed but unknown profile is refused before processing.
    assert 'if not exist "profiles\\!PROFILE!.json" goto custom_missing' in custom
    for label in ("custom_invalid", "custom_missing"):
        section = _section(label)
        assert "Nothing was processed." in section
        assert "python" not in section
        assert "goto profile_menu" in section


def test_confirmation_shows_profile_before_running():
    confirm = _section("confirm_process")
    shown = confirm.index("Selected profile: !PROFILE_LABEL!")
    asked = confirm.index("choice /c YN")
    ran = confirm.index("\npython -m image_processor process")
    assert shown < asked < ran
    # Answering N returns to the profile menu without processing.
    assert "if errorlevel 2 goto profile_menu" in confirm


def test_profile_menu_invalid_choice_loops_without_processing():
    menu = _section("profile_menu")
    assert "python" not in menu
    assert menu.rstrip().endswith("goto profile_menu")
