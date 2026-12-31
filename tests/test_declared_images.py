"""Minimal-model / declared-image rules (synthetic data only).

Owner model: minimal information in one simple Excel file is the basis.
A product with no declared image passes the image stage without error
(it is built without an image downstream); a declared image that is
missing, corrupt or cannot be bound to its variation combination is
reported with a clear ``held:`` row (simple Persian for the operator)
and exit code 1, so that product is held before import while other
products continue.  A rerun only completes what is left and never
breaks a healthy previous output; the manifest is never half-written.
"""
import json
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

from image_processor.config import Config
from image_processor.database import load_database
from image_processor.manifest import load_manifest, save_manifest
from image_processor.processor import find_ai_edited_sources, process
from image_processor.profile import profile_from_bundle

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _image(path: Path, color=(30, 30, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (100, 100), color).save(path)


def _write_profile(tmp_path, bundle):
    folder = tmp_path / "profiles"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{bundle['profile_id']}.json").write_text(
        json.dumps(bundle, ensure_ascii=False), encoding="utf-8")


MOBILE = {
    "profile_id": "probe_mobile",
    "schema_version": "profile-bundle.v1",
    # No profile_revision / store / catalog extras: optional fields absent.
    "catalog": {"images": {
        "policy": "variation-image-v1",
        "filename_template": "{sku}_{model}_{capacity}[_{view}].webp",
        "binding_selector": ["model", "capacity"],
        "attribute_values": {
            "model": {
                "iphone 15": {"value": "iPhone 15", "token": "iPhone15"},
                "iphone 15 pro": {"value": "iPhone 15 Pro",
                                  "token": "iPhone15Pro"},
            },
            "capacity": {
                "128": {"value": "128GB"},
                "256": {"value": "256GB", "token": "256GB"},
            },
            # Another category's attribute: must be ignored, not required.
            "color": {"black": {"value": "مشکی", "token": "Black"}},
        },
        "view_labels": [
            {"label": "front", "role": "variation", "view": "Front"},
            {"label": "hero", "role": "featured", "view": "Hero"},
        ],
        "roles": [
            {"role": "featured", "min": 0, "max": 1},
            {"role": "variation", "min": 1},
        ],
        # No default_role / alt templates / encoding / manifest_schema.
    }},
}

BAG = {
    "profile_id": "probe_bag",
    "schema_version": "profile-bundle.v1",
    "catalog": {"images": {
        "policy": "variation-image-v1",
        "filename_template": "{sku}_{color}[_{view}].webp",
        "binding_selector": "color",  # single string, not a list
        "attribute_values": {"color": {
            "black": {"value": "مشکی", "token": "Black"},
            "white": {"value": "سفید", "token": "White"},
        }},
        "view_labels": {"label": "front", "role": "variation",
                        "view": "Front"},
        "roles": [{"role": "variation", "min": 1},
                  {"role": "featured", "min": 0, "max": 1}],
    }},
}


def _cfg(tmp_path, profile_id, *, minimal_settings=False):
    ai_edited = tmp_path / "ai-edited"
    site = tmp_path / "site-ready"
    if minimal_settings:
        settings = {
            "paths": {
                "ai_edited_dir": str(ai_edited),
                "final_dir": str(site),
                "color_report": str(tmp_path / "report.xlsx"),
                "manifest": str(tmp_path / "manifest.json"),
            },
            "image_profile": {"profile_id": profile_id},
            # No files/encoding sections, no product_db/color_map/source.
        }
        settings_path = tmp_path / "settings.json"
        settings_path.write_text(json.dumps(settings), encoding="utf-8")
        cfg = Config.load(settings_path, base_dir=tmp_path)
    else:
        cfg = Config.load(base_dir=PROJECT_ROOT).with_paths(
            ai_edited_dir=str(ai_edited),
            final_dir=str(site),
            product_db=str(tmp_path / "no-db.xlsx"),
            color_map=str(tmp_path / "no-map.xlsx"),
            color_report=str(tmp_path / "report.xlsx"),
            manifest=str(tmp_path / "manifest.json"),
        ).with_profile(profile_id)
        # Custom profiles live under the config base dir; point the
        # profile lookup at tmp_path by rebasing a copy of the config.
        if profile_id.startswith("probe_"):
            settings = {
                "paths": {
                    "ai_edited_dir": str(ai_edited),
                    "final_dir": str(site),
                    "color_report": str(tmp_path / "report.xlsx"),
                    "manifest": str(tmp_path / "manifest.json"),
                },
                "encoding": dict(cfg.encoding),
                "image_profile": {"profile_id": profile_id},
            }
            settings_path = tmp_path / "settings.json"
            settings_path.write_text(json.dumps(settings), encoding="utf-8")
            cfg = Config.load(settings_path, base_dir=tmp_path)
    return ai_edited, site, cfg


def _manifest(tmp_path):
    path = tmp_path / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _missing(tmp_path):
    wb = openpyxl.load_workbook(tmp_path / "report.xlsx")
    return [tuple("" if c is None else c for c in row)
            for row in wb["missing"].iter_rows(min_row=2, values_only=True)]


def _held(tmp_path):
    return [r for r in _missing(tmp_path) if str(r[2]).startswith("held:")]


def _outputs(site):
    return sorted(p.relative_to(site).as_posix()
                  for p in site.rglob("*.webp")) if site.exists() else []


def test_mobile_model_capacity_and_bag_color_fresh_profiles(tmp_path):
    _write_profile(tmp_path, MOBILE)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_mobile")
    _image(ai_edited / "M1" / "iphone 15 128 front.png")
    _image(ai_edited / "M1" / "256 iphone 15 pro front.png")
    _image(ai_edited / "M1" / "iphone 15 256 hero.png")
    (ai_edited / "M-EMPTY").mkdir(parents=True)  # product without image
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == [
        "M1/M1_iPhone15Pro_256GB_Front.webp",
        "M1/M1_iPhone15_128GB_Front.webp",
        "M1/M1_iPhone15_256GB_Hero.webp",
    ]
    by_output = {e["output"]: e for e in _manifest(tmp_path).values()}
    # Each variation image is bound to its own combination.
    assert by_output["M1/M1_iPhone15_128GB_Front.webp"]["binding"] == {
        "type": "variation", "sku": "M1",
        "attributes": {"model": "iPhone 15", "capacity": "128GB"}}
    assert by_output["M1/M1_iPhone15Pro_256GB_Front.webp"]["binding"][
        "attributes"] == {"model": "iPhone 15 Pro", "capacity": "256GB"}
    assert _held(tmp_path) == []

    bag_tmp = tmp_path / "bag"
    _write_profile(bag_tmp, BAG)
    ai_edited, site, cfg = _cfg(bag_tmp, "probe_bag")
    _image(ai_edited / "B1" / "black front.png")
    _image(ai_edited / "B1" / "white.png")  # optional view absent
    (ai_edited / "B-EMPTY").mkdir(parents=True)
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == ["B1/B1_Black_Front.webp", "B1/B1_White.webp"]
    binds = {e["output"]: e["binding"]["attributes"]
             for e in _manifest(bag_tmp).values()}
    assert binds == {"B1/B1_Black_Front.webp": {"color": "مشکی"},
                     "B1/B1_White.webp": {"color": "سفید"}}


def test_no_declared_image_passes_without_error(tmp_path):
    _write_profile(tmp_path, MOBILE)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_mobile")
    # The whole ai-edited folder is absent: nothing declared, no error.
    assert find_ai_edited_sources(cfg) == []
    assert process([], cfg) == 0
    # An empty product folder beside a healthy product is also fine,
    # even though this profile requires a variation image when declared.
    _image(ai_edited / "M1" / "iphone 15 128 front.png")
    (ai_edited / "M-EMPTY").mkdir(parents=True)
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _held(tmp_path) == []


def test_only_policy_required_image_is_an_error(tmp_path, config):
    # Shoes: featured is optional (min 0), variation is required (min 1).
    ai_edited, site, cfg = _cfg(tmp_path, "example_shoes")
    _image(ai_edited / "SH-HERO" / "black hero.png")
    _image(ai_edited / "SH-OK" / "white front.png")
    (ai_edited / "SH-EMPTY").mkdir(parents=True)
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _outputs(site) == ["SH-OK/SH-OK_White_Front.webp"]
    assert {r[0] for r in _held(tmp_path)} == {"SH-HERO"}

    # Accessories: every role is optional, gallery-only passes.
    acc_tmp = tmp_path / "acc"
    ai_edited, site, cfg = _cfg(acc_tmp, "example_accessories")
    _image(ai_edited / "A1" / "gallery 1.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == ["A1/A1_Gallery_01.webp"]


def test_corrupt_declared_image_held_rerun_completes_only_left(tmp_path):
    _write_profile(tmp_path, MOBILE)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_mobile")
    _image(ai_edited / "M1" / "iphone 15 128 front.png")
    bad = ai_edited / "M1" / "iphone 15 256 front.png"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"not an image")
    _image(ai_edited / "M2" / "iphone 15 128 front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    # Other product continued; healthy image of the held product is kept.
    assert _outputs(site) == [
        "M1/M1_iPhone15_128GB_Front.webp",
        "M2/M2_iPhone15_128GB_Front.webp",
    ]
    held = _held(tmp_path)
    assert [r[0] for r in held] == ["M1"]
    assert "نگه داشته شود" in held[0][2]
    assert "ساخته نشود" in held[0][2]
    healthy = site / "M1" / "M1_iPhone15_128GB_Front.webp"
    before = healthy.read_bytes()
    # Fix the declared image: rerun completes only what was left.
    _image(bad, (200, 0, 0))
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert healthy.read_bytes() == before
    assert "M1/M1_iPhone15_256GB_Front.webp" in _outputs(site)
    assert _held(tmp_path) == []


def test_unbindable_declared_image_held_until_label_fixed(tmp_path):
    _write_profile(tmp_path, MOBILE)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_mobile")
    _image(ai_edited / "M1" / "iphone 15 128 front.png")
    _image(ai_edited / "M1" / "iphone 15 front.png")  # capacity missing
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert [r[0] for r in _held(tmp_path)] == ["M1"]
    (ai_edited / "M1" / "iphone 15 front.png").rename(
        ai_edited / "M1" / "iphone 15 256 front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == [
        "M1/M1_iPhone15_128GB_Front.webp",
        "M1/M1_iPhone15_256GB_Front.webp",
    ]


def test_manifest_declared_missing_held_every_rerun(tmp_path):
    _write_profile(tmp_path, BAG)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_bag")
    _image(ai_edited / "B1" / "black front.png")
    _image(ai_edited / "B2" / "white front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    # Declared image and its output both disappear.
    (site / "B1" / "B1_Black_Front.webp").unlink()
    (ai_edited / "B1" / "black front.png").unlink()
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert [r[0] for r in _held(tmp_path)] == ["B1"]
    # The declaration is kept, so the hold repeats instead of vanishing,
    # and the healthy product is untouched.
    assert "B1/black front.png" in _manifest(tmp_path)
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _outputs(site) == ["B2/B2_White_Front.webp"]
    # Restoring the source regenerates only that image.
    _image(ai_edited / "B1" / "black front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == [
        "B1/B1_Black_Front.webp", "B2/B2_White_Front.webp"]


def test_corrupt_existing_output_regenerated_on_rerun(tmp_path):
    _write_profile(tmp_path, BAG)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_bag")
    _image(ai_edited / "B1" / "black front.png")
    _image(ai_edited / "B1" / "white front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    healthy = site / "B1" / "B1_White_Front.webp"
    before = healthy.read_bytes()
    (site / "B1" / "B1_Black_Front.webp").write_bytes(b"junk")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    with Image.open(site / "B1" / "B1_Black_Front.webp") as img:
        assert img.format == "WEBP"
    assert healthy.read_bytes() == before


def test_reprocess_corrupt_source_keeps_healthy_prior(tmp_path):
    _write_profile(tmp_path, BAG)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_bag")
    _image(ai_edited / "B1" / "black front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    before_manifest = _manifest(tmp_path)
    before_output = (site / "B1" / "B1_Black_Front.webp").read_bytes()
    (ai_edited / "B1" / "black front.png").write_bytes(b"junk")
    # Prior healthy output covers the product: warning row, no hold.
    assert process(find_ai_edited_sources(cfg), cfg, reprocess=True) == 0
    assert _manifest(tmp_path) == before_manifest
    assert (site / "B1" / "B1_Black_Front.webp").read_bytes() == before_output
    assert _held(tmp_path) == []


def test_half_written_manifest_stops_clearly_and_untouched(tmp_path):
    _write_profile(tmp_path, BAG)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_bag")
    _image(ai_edited / "B1" / "black front.png")
    half = '{"B1/black front.png": {"output": "B1/B1_Black_Front.webp", "cod'
    (tmp_path / "manifest.json").write_text(half, encoding="utf-8")
    with pytest.raises(SystemExit, match="مانیفست ناقص یا خراب"):
        process(find_ai_edited_sources(cfg), cfg)
    assert (tmp_path / "manifest.json").read_text(encoding="utf-8") == half
    assert _outputs(site) == []


def test_save_manifest_failure_keeps_previous_manifest(tmp_path):
    _write_profile(tmp_path, BAG)
    _, _, cfg = _cfg(tmp_path, "probe_bag")
    save_manifest({"a": {"output": "A/a.webp"}}, cfg)
    before = (tmp_path / "manifest.json").read_text(encoding="utf-8")
    with pytest.raises(TypeError):
        save_manifest({"bad": object()}, cfg)
    assert (tmp_path / "manifest.json").read_text(encoding="utf-8") == before
    assert not (tmp_path / "manifest.json.tmp").exists()
    assert load_manifest(cfg) == {"a": {"output": "A/a.webp"}}


def test_manifest_entry_missing_optional_fields_still_counts(tmp_path):
    ai_edited, site, cfg = _cfg(tmp_path, "example_shoes")
    _image(ai_edited / "SH1" / "black front.png")
    _image(site / "SH1" / "SH1_Black_Front.webp")
    # Legacy entry: no role / binding / profile_id fields at all.
    (tmp_path / "manifest.json").write_text(json.dumps(
        {"SH1/black front.png": {"output": "SH1/SH1_Black_Front.webp",
                                 "code": "SH1"}}), encoding="utf-8")
    _image(ai_edited / "SH1" / "white hero.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == [
        "SH1/SH1_Black_Front.webp", "SH1/SH1_White_Hero.webp"]


def test_minimal_settings_and_missing_optional_fields(tmp_path):
    _write_profile(tmp_path, BAG)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_bag",
                                minimal_settings=True)
    _image(ai_edited / "B1" / "black front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == ["B1/B1_Black_Front.webp"]
    # CLI usage must not crash on the absent optional paths either.
    from image_processor.cli import _print_usage
    _print_usage(cfg)


def test_root_folder_declared_image_held_others_continue(tmp_path):
    _write_profile(tmp_path, BAG)
    ai_edited, site, cfg = _cfg(tmp_path, "probe_bag")
    _image(ai_edited / "black front.png")  # no product-code folder
    _image(ai_edited / "B1" / "white front.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _outputs(site) == ["B1/B1_White_Front.webp"]
    assert len(_held(tmp_path)) == 1


def _luxbaz_cfg(tmp_path, config, db_rows, db_header, map_rows=(
        ("مشکی", "Black"), ("قهوه‌ای", "Brown"))):
    ai_edited = tmp_path / "ai-edited"
    site = tmp_path / "site-ready"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(db_header)
    for row in db_rows:
        ws.append(row)
    db = tmp_path / "db.xlsx"
    wb.save(db)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Persian", "English"])
    for row in map_rows:
        ws.append(list(row))
    cmap = tmp_path / "map.xlsx"
    wb.save(cmap)
    cfg = config.with_paths(
        ai_edited_dir=str(ai_edited), final_dir=str(site),
        product_db=str(db), color_map=str(cmap),
        color_report=str(tmp_path / "report.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    )
    return ai_edited, site, cfg


def test_minimal_excel_no_color_column_and_no_image_product(
        tmp_path, config):
    # Minimal Excel: only the product code column (plus a name).  BA2 is
    # declared with no image at all; BA1 has its required Main image.
    ai_edited, site, cfg = _luxbaz_cfg(
        tmp_path, config,
        [["BA1", "کیف"], ["BA2", "کیف بدون عکس"]],
        ["کد محصول", "نام"])
    _image(ai_edited / "BA1" / "مشکی- شاخص ۱.png")
    (ai_edited / "BA2").mkdir(parents=True)
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert _outputs(site) == ["BA1/BA1_Black_Main.webp"]
    assert _missing(tmp_path) == []


def test_luxbaz_corrupt_main_held_rerun_completes(tmp_path, config):
    ai_edited, site, cfg = _luxbaz_cfg(
        tmp_path, config,
        [["BA1"] + [""] * 12 + ["مشکی | قهوه‌ای"],
         ["BA2"] + [""] * 12 + ["مشکی"]],
        ["کد محصول"] + ["x"] * 12 + ["رنگ"])
    bad = ai_edited / "BA1" / "مشکی- شاخص ۱.png"
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"junk")
    _image(ai_edited / "BA1" / "قهوه‌ای.png")
    _image(ai_edited / "BA2" / "مشکی- شاخص ۱.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _outputs(site) == ["BA1/BA1_Brown.webp", "BA2/BA2_Black_Main.webp"]
    assert [r[0] for r in _held(tmp_path)] == ["BA1"]
    healthy = (site / "BA2" / "BA2_Black_Main.webp").read_bytes()
    _image(bad)
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert "BA1/BA1_Black_Main.webp" in _outputs(site)
    assert (site / "BA2" / "BA2_Black_Main.webp").read_bytes() == healthy


def test_database_optional_config_and_sheet_fallback(tmp_path, config):
    ai_edited, site, cfg = _luxbaz_cfg(
        tmp_path, config,
        [["BA1"] + [""] * 12 + ["مشکی"]],
        ["کد محصول"] + ["x"] * 12 + ["رنگ"])
    # Partial database/color_map config: no header_row, no column numbers,
    # and a sheet name that does not exist in the single-sheet workbook.
    cfg = cfg.with_sections(
        database={"code_header": "کد محصول", "color_header": "رنگ",
                  "sheet": "Products"},
        color_map={"sheet": "Colors"})
    products, _ = load_database(cfg)
    assert [name for name, _ in products["BA1"]] == ["black"]


def test_profile_selector_without_labels_is_clear_config_error():
    bundle = json.loads(json.dumps(BAG))
    del bundle["catalog"]["images"]["attribute_values"]
    with pytest.raises(SystemExit, match="attribute_values"):
        profile_from_bundle(bundle)
    # Minimal profile with every optional field absent still loads.
    minimal = profile_from_bundle({
        "profile_id": "x1", "schema_version": "profile-bundle.v1",
        "catalog": {"images": {"policy": "generic-gallery-v1",
                               "filename_template": "{sku}[_{view}].webp"}}})
    assert minimal.roles == ()
    assert minimal.output_stem("S1", minimal.parse_filename("1")) == "S1"
