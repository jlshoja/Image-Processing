"""Stage B tests (ECOSYSTEM_CONTRACT 1.1.1): I1 exact paths/fuzzy opt-in,
I2 ``process --reprocess``, I3 config-driven overrides + embedded color
vectors, I4 default ``main-gallery-count-v1`` holds + embedded image-policy
vectors (IMG-001..IMG-007, default and legacy). All fixtures are temp dirs.
"""
import json
import logging
from pathlib import Path

import openpyxl
import pytest
from PIL import Image

import image_processor.cli as cli
from image_processor.color_naming import canonical_color
from image_processor.config import Config, resolve_path
from image_processor.database import load_database, locate_file, require_inputs
from image_processor.naming import color_filename_token
from image_processor.processor import find_ai_edited_sources, process, select_pending
from image_processor.text import norm_text, slug

TESTS_DIR = Path(__file__).parent
COLOR_VECTORS = json.loads((TESTS_DIR / "color_vectors.json").read_text(encoding="utf-8"))
IMAGE_VECTORS = json.loads(
    (TESTS_DIR / "image_policy_vectors.json").read_text(encoding="utf-8")
)

PERSIAN = {"Blue": "آبی", "Red": "قرمز"}
VIEW_LABEL = {"Main": " شاخص ۱", "Gallery_01": " شاخص ۲", "": ""}


def _image(path: Path, color=(40, 90, 180)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (120, 120), color).save(path)


def _workbooks(tmp_path, products):
    tmp_path.mkdir(parents=True, exist_ok=True)
    db = tmp_path / "db.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["کد محصول"] + [None] * 12 + ["رنگ"])
    for sku, colors in products.items():
        ws.append([sku] + [None] * 12 + [" | ".join(PERSIAN[c] for c in colors)])
    wb.save(db)
    cmap = tmp_path / "map.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Persian", "English", "Color code"])
    for english, persian in PERSIAN.items():
        ws.append([persian, english, "#000000"])
    wb.save(cmap)
    return db, cmap


def _cfg(tmp_path, config, products, mode=None):
    db, cmap = _workbooks(tmp_path, products)
    cfg = config.with_paths(
        ai_edited_dir=str(tmp_path / "ai-edited"),
        final_dir=str(tmp_path / "site-ready"),
        product_db=str(db),
        color_map=str(cmap),
        color_report=str(tmp_path / "color.xlsx"),
        manifest=str(tmp_path / "manifest.json"),
    )
    if mode is not None:
        cfg = cfg.with_sections(image_policy={"mode": mode})
    return cfg


def _source(tmp_path, sku, color, view, name=None):
    filename = name or f"{PERSIAN[color]}{VIEW_LABEL[view]}.png"
    path = tmp_path / "ai-edited" / sku / filename
    _image(path)
    return path


def _missing_rows(tmp_path):
    wb = openpyxl.load_workbook(tmp_path / "color.xlsx")
    return [
        tuple("" if c is None else c for c in row)
        for row in wb["missing"].iter_rows(min_row=2, values_only=True)
    ]


def _manifest(tmp_path):
    path = tmp_path / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _site_files(tmp_path):
    site = tmp_path / "site-ready"
    if not site.exists():
        return []
    return sorted(
        p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file()
    )


# ---------------------------------------------------------------- I4 vectors
@pytest.mark.parametrize("vector", IMAGE_VECTORS["vectors"], ids=lambda v: v["id"])
@pytest.mark.parametrize("mode_key,mode", [
    ("image_processing_default", None),  # tracked settings default
    ("image_processing_legacy", "legacy"),
])
def test_image_policy_vectors(tmp_path, config, vector, mode_key, mode):
    sku = vector["product"]["sku"]
    cfg = _cfg(tmp_path, config, {sku: vector["product"]["database_colors"]}, mode)
    site = tmp_path / "site-ready"
    for rel in vector["existing_site_ready"]:
        _image(site / rel)
    if vector["manifest_existing"]:
        manifest = {
            entry["source"]: dict(entry["record"])
            for entry in vector["manifest_existing"]
        }
        (tmp_path / "manifest.json").write_text(
            json.dumps(manifest), encoding="utf-8"
        )
    for pending in vector["pending_sources"]:
        _source(tmp_path, sku, pending["color"], pending["view"])

    before_files = set(_site_files(tmp_path))
    before_manifest = _manifest(tmp_path)
    exit_code = process(find_ai_edited_sources(cfg), cfg)
    expected = vector["expected"][mode_key]

    assert exit_code == expected["exit_code"]
    new_files = sorted(set(_site_files(tmp_path)) - before_files)
    assert new_files == sorted(expected["new_images_written"])
    assert len(_manifest(tmp_path)) - len(before_manifest) == expected[
        "manifest_entries_added"
    ]
    for key, record in before_manifest.items():
        assert _manifest(tmp_path)[key] == record  # existing entries preserved
    for rel in vector["existing_site_ready"]:
        assert (site / rel).exists()  # existing files preserved
    held = [row for row in _missing_rows(tmp_path) if row[2].startswith("held:")]
    if mode is None:
        assert held == [
            (row["product_code"], row["color"], row["problem"])
            for row in expected["missing_held_rows"]
        ]
    else:
        assert held == []


def test_absent_image_policy_section_defaults_to_count_policy(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]})
    settings = dict(cfg.settings)
    settings.pop("image_policy", None)
    cfg = cfg.with_sections(**{})  # copy
    object.__setattr__(cfg, "settings", settings)
    assert cfg.image_policy_mode == "main-gallery-count-v1"
    _source(tmp_path, "AB1", "Blue", "Gallery_01")
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _site_files(tmp_path) == []


def test_unknown_image_policy_mode_fails_before_processing(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]}, mode="strict-ish")
    _source(tmp_path, "AB1", "Blue", "Main")
    with pytest.raises(SystemExit, match="unknown image_policy.mode"):
        process(find_ai_edited_sources(cfg), cfg)
    assert not (tmp_path / "site-ready").exists()


def test_held_product_does_not_stop_valid_product(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"], "CD2": ["Blue", "Red"]})
    _source(tmp_path, "AB1", "Blue", "Main")
    _source(tmp_path, "CD2", "Blue", "Main")
    _source(tmp_path, "CD2", "Red", "Main")
    _source(tmp_path, "EF3", "Blue", "Gallery_01")  # also held (missing Main)
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _site_files(tmp_path) == ["AB1/AB1_Blue_Main.webp"]
    held = [r for r in _missing_rows(tmp_path) if r[2].startswith("held:")]
    assert {r[0] for r in held} == {"CD2", "EF3"}
    # Re-running repeats the same holds and still writes nothing for them.
    assert process(find_ai_edited_sources(cfg), cfg) == 1
    assert _site_files(tmp_path) == ["AB1/AB1_Blue_Main.webp"]


def test_legacy_mode_is_logged(tmp_path, config, caplog):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]}, mode="legacy")
    _source(tmp_path, "AB1", "Blue", "Gallery_01")
    with caplog.at_level(logging.INFO):
        assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert "image_policy.mode=legacy" in caplog.text


# ----------------------------------------------------------------------- I1
def test_tracked_settings_use_exact_common_data_paths_and_columns(config):
    # Read the tracked file directly: the `config` fixture merges the
    # operator's untracked settings.local.json, whose absolute-path
    # overrides must not affect assertions about tracked defaults.
    tracked = json.loads(
        (config.base_dir / "settings.json").read_text(encoding="utf-8")
    )
    assert tracked["paths"]["product_db"] == "../Common Data/Product Database.xlsx"
    assert tracked["paths"]["color_map"] == "../Common Data/color_mapping.xlsx"
    assert tracked["paths"]["allow_fuzzy_match"] is False
    assert tracked["database"]["code_column"] == 1
    assert tracked["database"]["color_column"] == 14
    assert tracked["image_policy"]["mode"] == "main-gallery-count-v1"


def test_relative_config_paths_resolve_from_project_root(tmp_path):
    proj = tmp_path / "Image Processing"
    common = tmp_path / "Common Data"
    proj.mkdir()
    common.mkdir()
    (common / "Product Database.xlsx").write_bytes(b"x")
    (common / "color_mapping.xlsx").write_bytes(b"x")
    for value in (
        "../Common Data/Product Database.xlsx",
        "../Common Data/color_mapping.xlsx",
    ):
        assert resolve_path(proj, value).is_file()  # exact lookup, no fuzzy


def test_exact_path_found_and_missing_exact_fails_listing_candidates(tmp_path, config):
    real = tmp_path / "Product Database.xlsx"
    real.write_bytes(b"")
    found, _ = locate_file(real)
    assert found == real
    cfg = config.with_paths(
        product_db=str(tmp_path / "Product Database .xlsx"),
        color_map=str(real),
    )
    with pytest.raises(SystemExit) as exc:
        require_inputs(cfg)
    assert "Product Database.xlsx" in str(exc.value)  # candidate listed


def test_fuzzy_opt_in_warns_with_both_names(tmp_path, config, caplog):
    real = tmp_path / "Product Database.xlsx"
    real.write_bytes(b"")
    cmap = tmp_path / "color_mapping.xlsx"
    cmap.write_bytes(b"")
    cfg = config.with_paths(
        product_db=str(tmp_path / "Product Database .xlsx"),
        color_map=str(cmap),
    )
    paths = dict(cfg.settings["paths"], allow_fuzzy_match=True)
    cfg = cfg.with_sections(paths=paths)
    with caplog.at_level(logging.WARNING):
        resolved = require_inputs(cfg)
    assert resolved.product_db_path == real
    assert "Product Database.xlsx" in caplog.text
    assert "Product Database .xlsx" in caplog.text
    assert any(r.levelno == logging.WARNING for r in caplog.records)


def test_header_first_columns_win_over_fallback(tmp_path, config):
    db = tmp_path / "db.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["decoy", "کد محصول", "رنگ"] + [None] * 11)
    ws.append(["XX", "AB1", "آبی"] + [None] * 11)
    wb.save(db)
    _, cmap = _workbooks(tmp_path / "wb2", {})
    cfg = config.with_paths(product_db=str(db), color_map=str(cmap))
    products, _ = load_database(cfg)
    assert [name for name, _ in products["AB1"]] == ["blue"]


def test_fallback_columns_1_and_14_when_headers_missing(tmp_path, config, caplog):
    db = tmp_path / "db.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["x"] * 14)  # no matching headers
    ws.append(["AB1"] + [None] * 12 + ["آبی | قرمز"])
    wb.save(db)
    _, cmap = _workbooks(tmp_path / "wb2", {})
    cfg = config.with_paths(product_db=str(db), color_map=str(cmap))
    with caplog.at_level(logging.WARNING):
        products, _ = load_database(cfg)
    assert [name for name, _ in products["AB1"]] == ["blue", "red"]
    assert "not found in workbook header row" in caplog.text
    assert "fallback column 1" in caplog.text
    assert "fallback column 14" in caplog.text


# ----------------------------------------------------------------------- I2
def test_reprocess_replaces_in_place_without_suffix(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]})
    _source(tmp_path, "AB1", "Blue", "Main")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    # Default rerun skips; reprocess reruns at the same path, no _02.
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert process(find_ai_edited_sources(cfg), cfg, reprocess=True) == 0
    assert _site_files(tmp_path) == ["AB1/AB1_Blue_Main.webp"]
    assert len(_manifest(tmp_path)) == 1


def test_reprocess_after_mapping_change_reports_stale_output(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]}, mode="legacy")
    _source(tmp_path, "AB1", "Blue", "Main")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    # Mapping change: آبی now maps to Azure.
    cmap = tmp_path / "map.xlsx"
    wb = openpyxl.load_workbook(cmap)
    wb.active["B2"] = "Azure"
    wb.save(cmap)
    assert process(find_ai_edited_sources(cfg), cfg, reprocess=True) == 0
    assert _site_files(tmp_path) == [
        "AB1/AB1_Azure_Main.webp",
        "AB1/AB1_Blue_Main.webp",  # stale file left in place, never deleted
    ]
    manifest = _manifest(tmp_path)
    assert list(manifest.values())[0]["output"] == "AB1/AB1_Azure_Main.webp"
    assert ("AB1", "", "stale output: AB1/AB1_Blue_Main.webp") in _missing_rows(
        tmp_path
    )


def test_reprocess_collision_with_other_source_still_suffixes(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]}, mode="legacy")
    _source(tmp_path, "AB1", "Blue", "Main", name="آبی شاخص ۱.png")
    _source(tmp_path, "AB1", "Blue", "Main", name="آبی شاخص 1.png")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    assert process(find_ai_edited_sources(cfg), cfg, reprocess=True) == 0
    assert _site_files(tmp_path) == [
        "AB1/AB1_Blue_Main.webp",
        "AB1/AB1_Blue_Main_02.webp",
    ]


def test_reprocess_failure_keeps_prior_entry_and_output(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]})
    src = _source(tmp_path, "AB1", "Blue", "Main")
    assert process(find_ai_edited_sources(cfg), cfg) == 0
    before = _manifest(tmp_path)
    src.write_bytes(b"not an image")
    assert process(find_ai_edited_sources(cfg), cfg, reprocess=True) == 0
    assert _manifest(tmp_path) == before
    assert (tmp_path / "site-ready" / "AB1" / "AB1_Blue_Main.webp").exists()
    assert any(
        r[2].startswith("could not convert image") for r in _missing_rows(tmp_path)
    )


def test_select_pending_default_skip_vs_reprocess(tmp_path, config):
    cfg = _cfg(tmp_path, config, {"AB1": ["Blue"]})
    src = _source(tmp_path, "AB1", "Blue", "Main")
    manifest = {"AB1/آبی شاخص ۱.png": {"output": "AB1/AB1_Blue_Main.webp"}}
    assert select_pending([src], manifest, cfg) == []
    assert select_pending([src], manifest, cfg, reprocess=True) == [src]
    stale = {"AB1/آبی شاخص ۱.png"}
    assert select_pending([src], manifest, cfg, stale_keys=stale) == [src]


def test_cli_process_reprocess_and_no_args(monkeypatch, config):
    calls = []
    monkeypatch.setattr(cli.Config, "load", classmethod(lambda cls: config))
    monkeypatch.setattr(cli, "find_ai_edited_sources", lambda cfg: [])
    monkeypatch.setattr(
        cli,
        "process",
        lambda sources, cfg, reprocess=False: calls.append(reprocess) or 1,
    )
    assert cli.main(["process", "--reprocess"]) == 1
    assert cli.main(["process"]) == 1
    assert calls == [True, False]
    assert cli.main([]) == 0  # usage, unchanged
    assert cli.main(["process", "--bogus"]) == 0  # usage, nothing run
    assert calls == [True, False]


# ----------------------------------------------------------------------- I3
@pytest.mark.parametrize(
    "vector", COLOR_VECTORS["persian_comparison_vectors"], ids=lambda v: v["id"]
)
def test_color_vectors_norm_text(vector):
    assert norm_text(vector["input"]) == vector["expected"]["Image Processing"]


@pytest.mark.parametrize(
    "vector", COLOR_VECTORS["filename_slug_vectors"], ids=lambda v: v["id"]
)
def test_color_vectors_slug(vector):
    assert slug(vector["input"]) == vector["expected"]["Image Processing"]


@pytest.mark.parametrize(
    "vector", COLOR_VECTORS["filename_override_vectors"], ids=lambda v: v["id"]
)
def test_color_vectors_overrides(vector, config):
    expected = vector["expected_mapped_token"]["Image Processing"]
    assert color_filename_token(vector["display_label"]) == expected
    assert (
        color_filename_token(vector["display_label"], config.color_name_overrides)
        == expected
    )


def test_color_vectors_family_default_stays_coffee(config):
    vector = COLOR_VECTORS["family_default_vectors"][0]
    assert vector["expected"]["Image Processing"] == "coffee"  # D-002
    assert canonical_color(slug(vector["input_display_or_key"]), config) == "coffee"
    assert config.settings["color_families"]["synonyms"]["nescafe"] == "coffee"


def test_custom_override_config_and_spaced_underscored_labels(config):
    custom = {"Sky Blue": "SkyBlue"}
    assert color_filename_token("Sky Blue", custom) == "SkyBlue"
    assert color_filename_token("Sky_Blue", custom) == "SkyBlue"
    # Built-in defaults still apply alongside custom overrides.
    assert color_filename_token("Café au Lait (Nescafé)", custom) == "Nescafe"
    assert color_filename_token("Dark Nescafe") == "Dark_Nescafe"
    assert color_filename_token("Nescafe") == "Nescafe"
    # Old settings without the key: defaults only.
    files = dict(config.settings["files"])
    files.pop("color_name_overrides", None)
    cfg = config.with_sections(files=files)
    assert cfg.color_name_overrides == {}
    assert color_filename_token(
        "Dark Café au Lait (Nescafé)", cfg.color_name_overrides
    ) == "Dark_Nescafe"
