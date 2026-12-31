"""Stage C / C8: end-to-end dry scenarios (synthetic data only).

Scenario A (mobile accessories, ``example_accessories``) and scenario B
(shoes, colour+size product with colour-bound photos,
``example_shoes``) run through the real ``process`` pipeline; the
``luxbaz_handbag`` profile is the regression freeze.  All paths are
``pathlib`` paths under ``tmp_path``; no network, no live site, and the
generic profiles never consult the Luxbaz product database or colour
mapping (both paths deliberately point at missing files).
"""

import json
from pathlib import Path

import pytest
from PIL import Image

from image_processor.config import Config
from image_processor.processor import find_ai_edited_sources, process
from image_processor.profile import load_image_profile, luxbaz_profile

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _image(path: Path, color=(30, 30, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 120), color).save(path)


def _cfg(tmp_path, config, profile_id):
    ai_edited = tmp_path / "ai-edited"
    site = tmp_path / "site-ready"
    cfg = config.with_paths(
        ai_edited_dir=str(ai_edited),
        final_dir=str(site),
        product_db=str(tmp_path / "no-db.xlsx"),
        color_map=str(tmp_path / "no-map.xlsx"),
        color_report=str(tmp_path / "report.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    ).with_profile(profile_id)
    return ai_edited, site, cfg


def _manifest_by_output(tmp_path):
    manifest = json.loads(
        (tmp_path / "manifest.json").read_text(encoding="utf-8"))
    return {entry["output"]: entry for entry in manifest.values()}


def test_c8_scenario_a_accessories_simple_and_variable(tmp_path, config):
    """Expectation: a simple product (no model label) and a variable
    product (model-bound gallery) both convert to WebP with role /
    binding manifest entries and no Luxbaz Main rule."""
    ai_edited, site, cfg = _cfg(tmp_path, config, "example_accessories")
    _image(ai_edited / "ACC-CABLE" / "hero.png")
    _image(ai_edited / "ACC-CABLE" / "gallery 1.png")
    _image(ai_edited / "ACC-CASE" / "x100 hero.png")
    _image(ai_edited / "ACC-CASE" / "x100 gallery 1.png")
    _image(ai_edited / "ACC-CASE" / "x200 back.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0

    assert sorted(p.name for p in (site / "ACC-CABLE").iterdir()) == [
        "ACC-CABLE_Gallery_01.webp",
        "ACC-CABLE_Hero.webp",
    ]
    assert sorted(p.name for p in (site / "ACC-CASE").iterdir()) == [
        "ACC-CASE_X100_Gallery_01.webp",
        "ACC-CASE_X100_Hero.webp",
        "ACC-CASE_X200_Back.webp",
    ]
    for path in site.rglob("*.webp"):
        with Image.open(path) as img:
            assert img.format == "WEBP"
        assert "_Main" not in path.name

    by_output = _manifest_by_output(tmp_path)
    cable_hero = by_output["ACC-CABLE/ACC-CABLE_Hero.webp"]
    assert cable_hero["profile_id"] == "example_accessories"
    assert cable_hero["role"] == "featured"
    assert cable_hero["binding"] == {
        "type": "product", "sku": "ACC-CABLE", "attributes": {}}
    case_gallery = by_output["ACC-CASE/ACC-CASE_X100_Gallery_01.webp"]
    assert case_gallery["role"] == "gallery"
    assert case_gallery["binding"] == {
        "type": "variation", "sku": "ACC-CASE",
        "attributes": {"model": "X100"}}
    case_back = by_output["ACC-CASE/ACC-CASE_X200_Back.webp"]
    assert case_back["binding"]["attributes"] == {"model": "X200"}
    assert (tmp_path / "report.xlsx").is_file()


def test_c8_scenario_b_shoes_colour_bound_photos(tmp_path, config):
    """Expectation: one photo per colour (no size label, no Main);
    the manifest binding carries colour only, so Import Builder can
    serve every size of that colour from the same photo."""
    ai_edited, site, cfg = _cfg(tmp_path, config, "example_shoes")
    _image(ai_edited / "SHOE-1" / "black hero.png")
    _image(ai_edited / "SHOE-1" / "black front.png")
    _image(ai_edited / "SHOE-1" / "white front.png")
    _image(ai_edited / "SHOE-1" / "قرمز جلو.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0

    assert sorted(p.name for p in (site / "SHOE-1").iterdir()) == [
        "SHOE-1_Black_Front.webp",
        "SHOE-1_Black_Hero.webp",
        "SHOE-1_Red_Front.webp",
        "SHOE-1_White_Front.webp",
    ]
    by_output = _manifest_by_output(tmp_path)
    black = by_output["SHOE-1/SHOE-1_Black_Front.webp"]
    assert black["role"] == "variation"
    assert black["binding"] == {
        "type": "variation", "sku": "SHOE-1",
        "attributes": {"color": "مشکی"}}
    hero = by_output["SHOE-1/SHOE-1_Black_Hero.webp"]
    assert hero["role"] == "featured" and hero["featured"] is True
    red = by_output["SHOE-1/SHOE-1_Red_Front.webp"]
    assert red["binding"]["attributes"] == {"color": "قرمز"}


def test_c8_generic_profile_needs_no_luxbaz_colour_settings(
        tmp_path, config):
    """C8 leak fix: a generic store's settings file carries only
    paths/files/encoding -- no Luxbaz database/colour sections."""
    ai_edited = tmp_path / "ai-edited"
    site = tmp_path / "site-ready"
    settings = {
        "paths": {
            "ai_edited_dir": str(ai_edited),
            "final_dir": str(site),
            "product_db": str(tmp_path / "no-db.xlsx"),
            "color_map": str(tmp_path / "no-map.xlsx"),
            "color_report": str(tmp_path / "report.xlsx"),
            "manifest": str(tmp_path / "manifest.json"),
        },
        "files": {},
        "encoding": dict(config.encoding),
        "image_profile": {"profile_id": "example_accessories"},
    }
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    cfg = Config.load(settings_path, base_dir=PROJECT_ROOT)
    _image(ai_edited / "ACC-1" / "x100 hero.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert (site / "ACC-1" / "ACC-1_X100_Hero.webp").is_file()
    # The Luxbaz workflow still refuses, clearly and before any work,
    # when its legacy colour sections are absent.
    luxbaz_cfg = cfg.with_profile("luxbaz_handbag")
    with pytest.raises(SystemExit, match="legacy color settings"):
        process([], luxbaz_cfg)


def test_c8_luxbaz_handbag_regression_freeze():
    """Golden behaviour freeze: policy, template, selector and the
    Main/Gallery_01 role counts are exactly the pre-C8 values."""
    profile = load_image_profile(PROJECT_ROOT, "luxbaz_handbag")
    assert profile.policy == "main-gallery-count-v1"
    assert profile.filename_template == "{sku}_{color}[_{view}].webp"
    assert profile.binding_selector == ("color",)
    assert luxbaz_profile().policy == profile.policy
    assert profile.role_violations([
        {"role": "featured", "attributes": {"color": "مشکی"}},
        {"role": "gallery", "attributes": {"color": "مشکی"}},
        {"role": "variation", "attributes": {"color": "آبی"}},
    ]) == []
    violations = profile.role_violations([
        {"role": "gallery", "attributes": {"color": "مشکی"}},
        {"role": "gallery", "attributes": {"color": "آبی"}},
    ])
    assert any("role featured" in v for v in violations)
    assert any("role gallery" in v for v in violations)
