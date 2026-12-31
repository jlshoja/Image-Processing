"""Stage C / C5: profile-driven image roles, naming and variation binding.

All filesystem paths are built with ``pathlib`` so the tests run unchanged
on Windows.  The second profiles have no mandatory color name in the Luxbaz
sense and no Luxbaz ``Main`` rule.
"""
import json
from pathlib import Path

import pytest
from PIL import Image

from image_processor.processor import find_ai_edited_sources, process
from image_processor.profile import (
    load_image_profile,
    luxbaz_profile,
    profile_from_bundle,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PROFILES_DIR = PROJECT_ROOT / "profiles"


def _image(path: Path, color=(30, 30, 30)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 120), color).save(path)


def _cfg(tmp_path, config, profile_id):
    ai_edited = tmp_path / "ai-edited"
    site = tmp_path / "site-ready"
    cfg = config.with_paths(
        ai_edited_dir=str(ai_edited),
        final_dir=str(site),
        # Deliberately missing: generic profiles must not need the Luxbaz
        # product database or color mapping.
        product_db=str(tmp_path / "no-db.xlsx"),
        color_map=str(tmp_path / "no-map.xlsx"),
        color_report=str(tmp_path / "report.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    ).with_profile(profile_id)
    return ai_edited, site, cfg


def _manifest(tmp_path):
    return json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))


def test_shipped_profiles_load_and_luxbaz_is_unchanged():
    luxbaz = load_image_profile(PROJECT_ROOT, "luxbaz_handbag")
    assert luxbaz.policy == "main-gallery-count-v1"
    assert luxbaz.binding_selector == ("color",)
    shoes = load_image_profile(PROJECT_ROOT, "example_shoes")
    assert shoes.policy == "variation-image-v1"
    # C8: the shipped shoe profile binds photos by colour only, so one
    # colour photo serves every size (same selector as Import Builder).
    assert shoes.binding_selector == ("color",)
    accessories = load_image_profile(PROJECT_ROOT, "example_accessories")
    assert accessories.policy == "generic-gallery-v1"
    assert accessories.binding_selector == ("model",)
    # Built-in fallback keeps old installs without profiles/ working.
    assert luxbaz_profile().policy == "main-gallery-count-v1"


def test_variation_profile_names_and_binds_without_main_rule(tmp_path, config):
    ai_edited, site, cfg = _cfg(tmp_path, config, "example_shoes")
    # No "Main"/شاخص label anywhere: the Luxbaz count rule must not apply.
    # C8: colour-only binding -- no size label is needed or guessed.
    _image(ai_edited / "SH1" / "black front.png")
    _image(ai_edited / "SH1" / "مشکی بغل.png")
    _image(ai_edited / "SH1" / "white.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    names = sorted(p.name for p in (site / "SH1").iterdir())
    assert names == [
        "SH1_Black_Front.webp",
        "SH1_Black_Side.webp",
        "SH1_White.webp",
    ]
    for path in (site / "SH1").iterdir():
        with Image.open(path) as img:
            assert img.format == "WEBP"
    manifest = _manifest(tmp_path)
    by_output = {entry["output"]: entry for entry in manifest.values()}
    front = by_output["SH1/SH1_Black_Front.webp"]
    assert front["profile_id"] == "example_shoes"
    assert front["image_policy"] == "variation-image-v1"
    assert front["role"] == "variation"
    assert front["binding"] == {
        "type": "variation",
        "sku": "SH1",
        "attributes": {"color": "مشکی"},
    }
    assert front["alt_text"] == "SH1 مشکی Front"
    white = by_output["SH1/SH1_White.webp"]
    assert white["binding"]["attributes"] == {"color": "سفید"}


def test_variation_profile_rejects_incomplete_binding(tmp_path, config):
    ai_edited, site, cfg = _cfg(tmp_path, config, "example_shoes")
    _image(ai_edited / "SH2" / "front.png")  # colour missing: no guessing
    _image(ai_edited / "SH2" / "black front.png")
    # Declared-but-unbindable image: the product is held (exit 1, held
    # report row) so it is not built incomplete; the healthy image is
    # still written so a rerun only completes what is left.
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    names = sorted(p.name for p in (site / "SH2").iterdir())
    assert names == ["SH2_Black_Front.webp"]
    # The arbitrary-combination capability itself is unchanged: a
    # synthetic color+size selector still rejects a missing size.
    bundle = json.loads(
        (PROFILES_DIR / "example_shoes.json").read_text(encoding="utf-8"))
    images = bundle["catalog"]["images"]
    images["binding_selector"] = ["color", "size"]
    images["filename_template"] = "{sku}_{color}_{size}_{view}.webp"
    images["attribute_values"]["size"] = {"42": "42", "43": "43"}
    two_axis = profile_from_bundle(bundle)
    assert two_axis.parse_filename("black front").problem == \
        "missing variation label(s): size"
    parsed = two_axis.parse_filename("black 42 front")
    assert parsed.attributes == {"color": "مشکی", "size": "42"}


def test_generic_gallery_profile_binds_by_model(tmp_path, config):
    ai_edited, site, cfg = _cfg(tmp_path, config, "example_accessories")
    _image(ai_edited / "AC1" / "x100 hero.png")
    _image(ai_edited / "AC1" / "x100 gallery 1.png")
    _image(ai_edited / "AC1" / "x200 back.png")
    _image(ai_edited / "AC1" / "gallery 2.png")  # whole-product gallery
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    names = sorted(p.name for p in (site / "AC1").iterdir())
    assert names == [
        "AC1_Gallery_02.webp",
        "AC1_X100_Gallery_01.webp",
        "AC1_X100_Hero.webp",
        "AC1_X200_Back.webp",
    ]
    manifest = _manifest(tmp_path)
    by_output = {entry["output"]: entry for entry in manifest.values()}
    hero = by_output["AC1/AC1_X100_Hero.webp"]
    assert hero["role"] == "featured" and hero["featured"] is True
    assert hero["binding"] == {
        "type": "variation", "sku": "AC1", "attributes": {"model": "X100"},
    }
    plain = by_output["AC1/AC1_Gallery_02.webp"]
    assert plain["role"] == "gallery"
    assert plain["binding"] == {"type": "gallery", "sku": "AC1", "attributes": {}}


def test_role_policy_holds_only_under_that_profile(tmp_path, config):
    ai_edited, site, cfg = _cfg(tmp_path, config, "example_accessories")
    _image(ai_edited / "AC2" / "x100 hero.png")
    _image(ai_edited / "AC2" / "x200 hero.png")  # featured max is 1
    _image(ai_edited / "AC3" / "x100 gallery 1.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert not (site / "AC2").exists()  # held: nothing written for AC2
    assert sorted(p.name for p in (site / "AC3").iterdir()) == [
        "AC3_X100_Gallery_01.webp"
    ]


def test_profile_validation_fails_before_processing():
    bundle = json.loads(
        (PROFILES_DIR / "example_shoes.json").read_text(encoding="utf-8")
    )
    bundle["catalog"]["images"]["policy"] = "no-such-policy"
    with pytest.raises(SystemExit, match="unknown images.policy"):
        profile_from_bundle(bundle)
    bundle = json.loads(
        (PROFILES_DIR / "example_shoes.json").read_text(encoding="utf-8")
    )
    bundle["catalog"]["images"]["binding_selector"] = []
    with pytest.raises(SystemExit, match="requires binding_selector"):
        profile_from_bundle(bundle)
    bundle = json.loads(
        (PROFILES_DIR / "example_shoes.json").read_text(encoding="utf-8")
    )
    bundle["catalog"]["images"]["typo_field"] = True
    with pytest.raises(SystemExit, match="unknown field"):
        profile_from_bundle(bundle)


def test_missing_second_profile_is_an_error_not_luxbaz_fallback(tmp_path):
    with pytest.raises(SystemExit, match="profile file not found"):
        load_image_profile(tmp_path, "example_shoes")
    # ...while the Luxbaz reference profile falls back to the built-in.
    assert load_image_profile(tmp_path, "luxbaz_handbag").is_luxbaz


def test_cli_profile_flag_selects_profile(config, monkeypatch):
    import image_processor.cli as cli

    seen = {}
    monkeypatch.setattr(cli.Config, "load", classmethod(lambda cls: config))
    monkeypatch.setattr(cli, "find_ai_edited_sources", lambda cfg: [])
    monkeypatch.setattr(
        cli, "process",
        lambda sources, cfg, reprocess=False: seen.update(
            profile=cfg.profile_id, reprocess=reprocess) or 0,
    )
    assert cli.main(["process", "--profile", "example_shoes", "--reprocess"]) == 0
    assert seen == {"profile": "example_shoes", "reprocess": True}
