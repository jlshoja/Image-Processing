from pathlib import Path

import openpyxl

from image_processor.database import load_color_entries, load_database, locate_file


def test_locate_file_tolerates_small_name_differences_only_when_opted_in(tmp_path):
    # Stage B I1: fuzzy matching is explicit opt-in; default is exact only.
    real = tmp_path / "Product Database - filled.xlsx"
    real.write_bytes(b"")
    found, candidates = locate_file(tmp_path / "Product Database .xlsx")
    assert found is None and candidates == [real]
    found, _ = locate_file(tmp_path / "Product Database .xlsx", allow_fuzzy_match=True)
    assert found == real
    other = tmp_path / "Product Database v2.xlsx"
    other.write_bytes(b"")
    found, candidates = locate_file(
        tmp_path / "Product Database .xlsx", allow_fuzzy_match=True
    )
    assert found is None and len(candidates) == 2  # ambiguous: list them, don't guess


def test_load_color_entries_keeps_original_english_names(tmp_path, config):
    cmap = tmp_path / "map.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Persian", "English", "Color code"])
    ws.append(["نسکافه ای", "Café au Lait (Nescafé)", "#A67B5B"])
    ws.append(["سورمه ای", "Navy Blue", "#000080"])
    wb.save(cmap)
    cfg = config.with_paths(color_map=str(cmap))
    assert load_color_entries(cfg) == [
        ("نسکافه ای", "Café au Lait (Nescafé)"),
        ("سورمه ای", "Navy Blue"),
    ]


def test_colors_without_reference_are_reported(tmp_path, config):
    db = tmp_path / "db.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["id", "کد محصول", "رنگ"])
    ws.append([1, "GH4", "آبی | قرمز | زرشکی"])
    wb.save(db)

    cmap = tmp_path / "map.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Persian", "English"])
    ws.append(["آبی", "Blue"])
    ws.append(["قرمز", "Red"])
    ws.append(["زرشکی", "Zorgh"])
    wb.save(cmap)

    cfg = config.with_paths(product_db=str(db), color_map=str(cmap))
    _, missing = load_database(cfg)
    assert (
        "GH4",
        "zorgh",
        "no reference color: add it to color_refs in settings.json",
    ) in missing
