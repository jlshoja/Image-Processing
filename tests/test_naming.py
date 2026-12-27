import pytest

from image_processor.naming import (
    build_standard_stem,
    color_filename_token,
    compile_color_patterns,
    parse_filename,
    parse_view_label,
)


@pytest.mark.parametrize(
    "label, expected",
    [
        ("نمای جلو", "Front"),
        ("جلو", "Front"),
        ("نمای بغل", "Side"),
        ("بغل", "Side"),
        ("نمای جانبی", "Side"),
        ("جانبی", "Side"),
        ("نمای پشت", "Back"),
        ("پشت", "Back"),
        ("نمای بالا", "Top"),
        ("بالا", "Top"),
        ("نمای بالا ۱", "Top_01"),
        ("بالا ۱", "Top_01"),
        ("نمای بالا۱", "Top_01"),
        ("بالا۱", "Top_01"),
        ("بالا 1", "Top_01"),
        ("نمای بالا ۲", "Top_02"),
        ("بالا ۲", "Top_02"),
        ("نمای بالا۲", "Top_02"),
        ("بالا۲", "Top_02"),
        ("بالا 2", "Top_02"),
        ("شاخص ۱", "Main"),
        ("شاخص 1", "Main"),
        ("شاخص ۲", "Gallery_01"),
        ("شاخص 2", "Gallery_01"),
        ("", ""),
    ],
)
def test_view_labels(label, expected):
    view, problem = parse_view_label(label)
    assert problem == ""
    assert view == expected


def test_top_without_number_is_not_confused_with_numbered_top():
    assert parse_view_label("نمای بالا")[0] == "Top"
    assert parse_view_label("نمای بالا ۱")[0] == "Top_01"
    assert parse_view_label("نمای بالا ۲")[0] == "Top_02"


def test_unlisted_persian_label_is_reported():
    view, problem = parse_view_label("نمای روبه‌رو")
    assert view == ""
    assert problem.startswith("unrecognized Persian label")


def test_color_tokens_from_mapping_english():
    assert color_filename_token("Navy Blue") == "Navy_Blue"
    assert color_filename_token("Pistachio Green") == "Pistachio_Green"
    assert color_filename_token("Café au Lait (Nescafé)") == "Nescafe"
    assert color_filename_token("Dark Café au Lait (Nescafé)") == "Dark_Nescafe"


def test_build_standard_stem():
    assert build_standard_stem("SHK-649", "Navy_Blue", "Main") == "SHK-649_Navy_Blue_Main"
    assert build_standard_stem("SHK-649", "Navy_Blue", "") == "SHK-649_Navy_Blue"
    assert build_standard_stem("SHK-649", "Navy_Blue", "Main", 2) == "SHK-649_Navy_Blue_Main_02"
    assert build_standard_stem("SHK-649", "Cream", "", 3) == "SHK-649_Cream_03"


def _patterns():
    return compile_color_patterns(
        [
            ("مشکی", "Black"),
            ("کرم", "Cream"),
            ("قهوه ای", "Brown"),
            ("سورمه ای", "Navy Blue"),
            ("سبز مغز پسته ای", "Pistachio Green"),
            ("موکا نسکافه ای", "Mocha"),
        ]
    )


@pytest.mark.parametrize(
    "filename, color, view",
    [
        ("سبز مغز پسته‌ای", "Pistachio Green", ""),
        ("سورمه‌ای - شاخص ۲", "Navy Blue", "Gallery_01"),
        ("قهوه‌ای نمای بغل", "Brown", "Side"),
        ("قهوه‌ای نمای پشت", "Brown", "Back"),
        ("قهوه‌ای", "Brown", ""),
        ("مشکی- شاخص ۱", "Black", "Main"),
        ("موکا نسکافه‌ای", "Mocha", ""),
        ("کرم", "Cream", ""),
    ],
)
def test_parse_filename_spacing_variations(filename, color, view):
    parsed = parse_filename(filename, _patterns())
    assert parsed.problem == ""
    assert parsed.color_english == color
    assert parsed.view == view


def test_parse_filename_does_not_silently_fix_non_spacing_variants():
    parsed = parse_filename("سرمه ای", _patterns())  # mapping says سورمه ای
    assert parsed.color_english == ""
    assert parsed.problem.startswith("unrecognized Persian label")
