from pathlib import Path

import openpyxl
import pytest
from PIL import Image

import image_processor.processor as processor
from image_processor.converter import convert, finalize, find_sources
from image_processor.processor import find_ai_edited_sources, process


def on_white(color, size=200, box=100):
    img = Image.new("RGB", (size, size), (255, 255, 255))
    off = (size - box) // 2
    img.paste(Image.new("RGB", (box, box), color), (off, off))
    return img


def names(folder: Path):
    return sorted(p.name for p in folder.iterdir() if p.suffix == ".png")


@pytest.fixture
def workspace(tmp_path, config):
    ai_edited = tmp_path / "ai-edited"
    output = tmp_path / "final"
    for folder, name, color in [
        ("AB1", "main.png", (40, 90, 180)),     # blue, featured
        ("AB1", "b.png", (200, 30, 30)),         # red
        ("AB1", "c.png", (200, 30, 30)),         # red again -> 02
        ("CD2", "x.png", (200, 30, 30)),         # single color product -> blue
        ("ZZ9", "y.png", (200, 30, 30)),         # not in database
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
    ws.append(["Persian", "English"])
    ws.append(["آبی", "Blue"])
    ws.append(["قرمز", "Red"])
    wb.save(cmap)

    cfg = config.with_paths(
        ai_edited_dir=str(ai_edited),
        output_dir=str(output),
        final_dir=str(tmp_path / "site-ready"),
        product_db=str(db),
        color_map=str(cmap),
        color_report=str(tmp_path / "color.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    )
    return tmp_path, cfg


def test_process_renames_by_color_without_converting(workspace):
    tmp_path, cfg = workspace
    process(find_ai_edited_sources(cfg), cfg)
    out = tmp_path / "final"
    assert names(out / "AB1") == ["AB1-blue-main.png", "AB1-red-01.png", "AB1-red-02.png"]
    assert names(out / "CD2") == ["CD2-blue-01.png"]       # single color, no detection
    assert names(out / "ZZ9") == ["ZZ9-red-01.png"]        # detected only
    # copied unchanged
    src = Image.open(tmp_path / "ai-edited" / "AB1" / "b.png")
    dst = Image.open(out / "AB1" / "AB1-red-01.png")
    assert src.size == dst.size and src.tobytes() == dst.tobytes()

    wb = openpyxl.load_workbook(tmp_path / "color.xlsx")
    missing = [row for row in wb["missing"].iter_rows(min_row=2, values_only=True)]
    problems = {(r[0], r[2]) for r in missing}
    assert ("EF3", "no entry in color mapping") in problems
    assert ("ZZ9", "code not found in database") in problems


def test_process_is_idempotent_and_recovers_deleted_outputs(workspace):
    tmp_path, cfg = workspace
    process(find_ai_edited_sources(cfg), cfg)
    out = tmp_path / "final"
    before = names(out / "AB1")
    process(find_ai_edited_sources(cfg), cfg)
    assert names(out / "AB1") == before

    (out / "AB1" / "AB1-red-01.png").unlink()
    process(find_ai_edited_sources(cfg), cfg)
    assert names(out / "AB1") == before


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
    assert len(names(tmp_path / "final" / "AB1")) == 3


def test_process_aborts_before_touching_images_when_database_missing(workspace):
    tmp_path, cfg = workspace
    cfg = cfg.with_paths(product_db=str(tmp_path / "nope.xlsx"))
    with pytest.raises(SystemExit) as exc:
        process(find_ai_edited_sources(cfg), cfg)
    assert "product database not found" in str(exc.value)
    assert not (tmp_path / "final").exists()


def test_single_color_product_does_not_need_reference_color(workspace):
    tmp_path, cfg = workspace
    wb = openpyxl.load_workbook(tmp_path / "db.xlsx")
    wb.active.append([4, "GH4", "زرشکی"])
    wb.save(tmp_path / "db.xlsx")
    cmap = openpyxl.load_workbook(tmp_path / "map.xlsx")
    cmap.active.append(["زرشکی", "Zorgh"])
    cmap.save(tmp_path / "map.xlsx")
    (tmp_path / "ai-edited" / "GH4").mkdir()
    on_white((200, 30, 30)).save(tmp_path / "ai-edited" / "GH4" / "z.png")

    process(find_ai_edited_sources(cfg), cfg)
    assert names(tmp_path / "final" / "GH4") == ["GH4-zorgh-01.png"]


def test_default_paths_use_organized_workflow_structure(config):
    base = config.base_dir
    assert config.source_dir == base / "data" / "input" / "originals"
    assert config.ai_edited_dir == base / "data" / "input" / "ai-edited"
    assert config.converted_dir == base / "data" / "output" / "ai-upload"
    assert config.output_dir == base / "data" / "output" / "processed"
    assert config.final_dir == base / "data" / "output" / "site-ready"
    assert config.color_report_path == base / "data" / "reports" / "color-report.xlsx"
    assert config.manifest_path == base / "data" / "output" / "processed" / "manifest.json"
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


def test_finalize_converts_processed_to_site_ready_webp(tmp_path, config):
    processed = tmp_path / "processed"
    (processed / "AB1").mkdir(parents=True)
    png_file = processed / "AB1" / "AB1-blue-01.png"
    on_white((40, 90, 180), size=600, box=500).save(png_file)
    webp_file = processed / "AB1" / "AB1-red-01.webp"
    on_white((200, 30, 30), size=120, box=100).save(webp_file, format="WEBP", quality=80)
    (processed / "manifest.json").write_text("{}", encoding="utf-8")
    png_before = png_file.read_bytes()
    webp_before = webp_file.read_bytes()

    site = tmp_path / "site-ready"
    cfg = config.with_paths(output_dir=str(processed), final_dir=str(site))
    out = finalize(cfg)
    assert sorted(p.name for p in out) == ["AB1-blue-01.webp", "AB1-red-01.webp"]
    for path in out:
        assert path.suffix == ".webp"
        assert path.parent == site / "AB1"
        assert path.stat().st_size <= config.encoding["max_bytes"]
    # intermediate processed files are unchanged
    assert png_file.read_bytes() == png_before
    assert webp_file.read_bytes() == webp_before


def test_finalize_creates_site_ready_folder_even_when_empty(tmp_path, config):
    processed = tmp_path / "processed"
    processed.mkdir()
    site = tmp_path / "site-ready"
    cfg = config.with_paths(output_dir=str(processed), final_dir=str(site))
    assert finalize(cfg) == []
    assert site.is_dir()


def test_finalize_refuses_output_inside_processed(tmp_path, config):
    processed = tmp_path / "processed"
    processed.mkdir()
    on_white((40, 90, 180)).save(processed / "a.png")
    cfg = config.with_paths(
        output_dir=str(processed),
        final_dir=str(processed / "site-ready"),
    )
    with pytest.raises(SystemExit) as exc:
        finalize(cfg)
    assert "refusing to write site-ready output inside processed images" in str(exc.value)
