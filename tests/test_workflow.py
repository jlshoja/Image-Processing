from pathlib import Path

import openpyxl
import pytest
from PIL import Image

import image_processor.processor as processor
from image_processor.converter import convert, find_sources
from image_processor.processor import find_ai_edited_sources, process


def on_white(color, size=200, box=100):
    img = Image.new("RGB", (size, size), (255, 255, 255))
    off = (size - box) // 2
    img.paste(Image.new("RGB", (box, box), color), (off, off))
    return img


def names(folder: Path):
    return sorted(p.name for p in folder.iterdir() if p.suffix == ".webp")


@pytest.fixture
def workspace(tmp_path, config):
    ai_edited = tmp_path / "ai-edited"
    site = tmp_path / "site-ready"
    for folder, name, color in [
        # filename says آبی (Blue): filename color must win over red pixels
        ("AB1", "آبی نمای جلو.png", (200, 30, 30)),
        ("AB1", "b.png", (200, 30, 30)),         # red (auto), no view
        ("AB1", "c.png", (200, 30, 30)),         # red again -> _02
        ("CD2", "x.png", (200, 30, 30)),         # single color product -> Blue
        ("ZZ9", "y.png", (200, 30, 30)),         # not in database -> detected Red
    ]:
        (ai_edited / folder).mkdir(parents=True, exist_ok=True)
        on_white(color).save(ai_edited / folder / name)

    db = tmp_path / "db.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["id", "کد محصول", "رنگ"])
    ws.append([1, "AB1", "آبی ۱ | قرمز ۲"])
    ws.append([2, "CD2", "آبی"])
    ws.append([3, "EF3", "فیروزه‌ایی"])  # no mapping
    wb.save(db)

    cmap = tmp_path / "map.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Persian", "English", "Color code"])
    ws.append(["آبی", "Blue", "#0000FF"])
    ws.append(["قرمز", "Red", "#FF0000"])
    wb.save(cmap)

    # Stage B D-007: these legacy-behavior tests (products without a Main,
    # duplicate Main suffixing, ...) run under the explicit legacy opt-in;
    # the new default main-gallery-count-v1 holds are covered in
    # tests/test_stage_b.py.
    cfg = config.with_paths(
        ai_edited_dir=str(ai_edited),
        final_dir=str(site),
        product_db=str(db),
        color_map=str(cmap),
        color_report=str(tmp_path / "color.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    ).with_sections(image_policy={"mode": "legacy"})
    return tmp_path, cfg


def _add_mapping_row(path: Path, row):
    wb = openpyxl.load_workbook(path)
    wb.active.append(row)
    wb.save(path)


def test_process_writes_standardized_webp_to_site_ready(workspace):
    tmp_path, cfg = workspace
    process(find_ai_edited_sources(cfg), cfg)
    site = tmp_path / "site-ready"
    assert names(site / "AB1") == [
        "AB1_Blue_Front.webp",
        "AB1_Red.webp",
        "AB1_Red_02.webp",
    ]
    assert names(site / "CD2") == ["CD2_Blue.webp"]     # single color, no detection
    assert names(site / "ZZ9") == ["ZZ9_Red.webp"]      # detected only
    for path in site.rglob("*.webp"):
        with Image.open(path) as img:
            assert img.format == "WEBP"
        assert path.stat().st_size <= cfg.encoding["max_bytes"]
    # filename Persian color wins over the actual pixel color (red pixels, Blue name)
    assert (site / "AB1" / "AB1_Blue_Front.webp").exists()
    # originals are untouched
    assert (tmp_path / "ai-edited" / "AB1" / "آبی نمای جلو.png").exists()
    assert (tmp_path / "ai-edited" / "AB1" / "b.png").exists()

    wb = openpyxl.load_workbook(tmp_path / "color.xlsx")
    missing = [row for row in wb["missing"].iter_rows(min_row=2, values_only=True)]
    problems = {(r[0], r[2]) for r in missing}
    assert ("EF3", "no entry in color mapping") in problems
    assert ("ZZ9", "code not found in database") in problems


def test_process_is_idempotent_and_recovers_deleted_outputs(workspace):
    tmp_path, cfg = workspace
    process(find_ai_edited_sources(cfg), cfg)
    site = tmp_path / "site-ready"
    before = names(site / "AB1")
    process(find_ai_edited_sources(cfg), cfg)
    assert names(site / "AB1") == before

    (site / "AB1" / "AB1_Red.webp").unlink()
    process(find_ai_edited_sources(cfg), cfg)
    assert names(site / "AB1") == before


def test_manifest_is_saved_per_image(workspace, monkeypatch):
    _, cfg = workspace
    calls = []
    real = processor.save_manifest

    def wrapped(manifest, config):
        calls.append(len(manifest))
        real(manifest, config)

    monkeypatch.setattr(processor, "save_manifest", wrapped)
    process(find_ai_edited_sources(cfg), cfg)
    assert max(calls) == 5 and calls[0] == 1


def test_corrupt_image_is_reported_not_fatal(workspace):
    tmp_path, cfg = workspace
    bad = tmp_path / "ai-edited" / "AB1" / "bad.png"
    bad.write_bytes(b"not an image")
    process(find_ai_edited_sources(cfg), cfg)
    wb = openpyxl.load_workbook(tmp_path / "color.xlsx")
    problems = [r[2] for r in wb["missing"].iter_rows(min_row=2, values_only=True)]
    assert any(p.startswith("could not read image") for p in problems)
    assert len(names(tmp_path / "site-ready" / "AB1")) == 3


def test_process_aborts_before_touching_images_when_database_missing(workspace):
    tmp_path, cfg = workspace
    cfg = cfg.with_paths(product_db=str(tmp_path / "nope.xlsx"))
    with pytest.raises(SystemExit) as exc:
        process(find_ai_edited_sources(cfg), cfg)
    assert "product database not found" in str(exc.value)
    assert not (tmp_path / "site-ready").exists()


def test_single_color_product_does_not_need_reference_color(workspace):
    tmp_path, cfg = workspace
    wb = openpyxl.load_workbook(tmp_path / "db.xlsx")
    wb.active.append([4, "GH4", "زرشکی"])
    wb.save(tmp_path / "db.xlsx")
    _add_mapping_row(tmp_path / "map.xlsx", ["زرشکی", "Zorgh"])
    (tmp_path / "ai-edited" / "GH4").mkdir()
    on_white((200, 30, 30)).save(tmp_path / "ai-edited" / "GH4" / "z.png")

    process(find_ai_edited_sources(cfg), cfg)
    assert names(tmp_path / "site-ready" / "GH4") == ["GH4_Zorgh.webp"]


def test_spacing_variation_is_accepted_without_asking(workspace):
    tmp_path, cfg = workspace
    _add_mapping_row(tmp_path / "map.xlsx", ["قهوه ای", "Brown", "#964B00"])
    folder = tmp_path / "ai-edited" / "SP1"
    folder.mkdir()
    on_white((101, 89, 90)).save(folder / "قهوه‌ای نمای بغل.png")

    process(find_ai_edited_sources(cfg), cfg)
    assert names(tmp_path / "site-ready" / "SP1") == ["SP1_Brown_Side.webp"]


def test_unlisted_persian_label_is_reported_and_skipped(workspace):
    tmp_path, cfg = workspace
    folder = tmp_path / "ai-edited" / "BA-1442"
    folder.mkdir()
    on_white((40, 50, 70)).save(folder / "سرمه‌ای.png")  # not in mapping

    process(find_ai_edited_sources(cfg), cfg)
    assert not (tmp_path / "site-ready" / "BA-1442").exists() or names(
        tmp_path / "site-ready" / "BA-1442"
    ) == []
    wb = openpyxl.load_workbook(tmp_path / "color.xlsx")
    problems = [r[2] for r in wb["missing"].iter_rows(min_row=2, values_only=True)]
    assert any(p.startswith("unrecognized Persian label") for p in problems)


def test_nescafe_and_dark_nescafe_overrides(workspace):
    tmp_path, cfg = workspace
    _add_mapping_row(tmp_path / "map.xlsx", ["نسکافه ای", "Café au Lait (Nescafé)"])
    _add_mapping_row(tmp_path / "map.xlsx", ["نسکافه ای پر رنگ", "Dark Café au Lait (Nescafé)"])
    folder = tmp_path / "ai-edited" / "NS1"
    folder.mkdir()
    on_white((160, 130, 110)).save(folder / "نسکافه‌ای.png")
    on_white((120, 95, 80)).save(folder / "نسکافه‌ای پر رنگ.png")

    process(find_ai_edited_sources(cfg), cfg)
    assert names(tmp_path / "site-ready" / "NS1") == [
        "NS1_Dark_Nescafe.webp",
        "NS1_Nescafe.webp",
    ]


def test_duplicate_view_labels_get_incrementing_suffix(workspace):
    tmp_path, cfg = workspace
    wb = openpyxl.load_workbook(tmp_path / "db.xlsx")
    wb.active.append([4, "DU1", "آبی"])
    wb.save(tmp_path / "db.xlsx")
    folder = tmp_path / "ai-edited" / "DU1"
    folder.mkdir()
    on_white((40, 90, 180)).save(folder / "آبی شاخص ۱.png")
    on_white((40, 90, 180)).save(folder / "آبی شاخص 1.png")
    on_white((40, 90, 180)).save(folder / "آبی.png")

    process(find_ai_edited_sources(cfg), cfg)
    assert names(tmp_path / "site-ready" / "DU1") == [
        "DU1_Blue.webp",
        "DU1_Blue_Main.webp",
        "DU1_Blue_Main_02.webp",
    ]


def test_process_creates_site_ready_folder_even_when_empty(tmp_path, config):
    ai_edited = tmp_path / "ai-edited"
    ai_edited.mkdir()
    db = tmp_path / "db.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["id", "کد محصول", "رنگ"])
    wb.save(db)
    cmap = tmp_path / "map.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["Persian", "English"])
    wb.save(cmap)
    site = tmp_path / "site-ready"
    cfg = config.with_paths(
        ai_edited_dir=str(ai_edited),
        final_dir=str(site),
        product_db=str(db),
        color_map=str(cmap),
        color_report=str(tmp_path / "color.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    )
    process(find_ai_edited_sources(cfg), cfg)
    assert site.is_dir()


def test_process_refuses_output_inside_ai_edited(workspace):
    tmp_path, cfg = workspace
    cfg = cfg.with_paths(final_dir=str(tmp_path / "ai-edited" / "site-ready"))
    with pytest.raises(SystemExit) as exc:
        process(find_ai_edited_sources(cfg), cfg)
    assert "refusing to write site-ready output inside ai-edited input" in str(exc.value)


def test_default_paths_use_organized_workflow_structure(config):
    base = config.base_dir
    assert config.source_dir == base / "data" / "input" / "originals"
    assert config.ai_edited_dir == base / "data" / "input" / "ai-edited"
    assert config.converted_dir == base / "data" / "output" / "ai-upload"
    assert config.final_dir == base / "data" / "output" / "site-ready"
    assert config.color_report_path == base / "data" / "reports" / "color-report.xlsx"
    assert config.manifest_path == base / "data" / "reports" / "manifest.json"
    assert config.product_db_path != config.color_map_path


def test_convert_refuses_output_inside_source(tmp_path, config):
    root = tmp_path / "source"
    root.mkdir()
    on_white((10, 20, 30)).save(root / "a.png")
    cfg = config.with_paths(
        source_dir=str(root),
        converted_dir=str(root / "converted"),
    )
    with pytest.raises(SystemExit) as exc:
        convert(find_sources(cfg), cfg)
    assert "refusing to write converted output inside source originals" in str(exc.value)
