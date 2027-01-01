"""Central configuration loading and path management.

All folder and file locations are resolved from ``settings.json`` (optionally
overridden by the machine-specific ``settings.local.json`` next to it). No
other module hardcodes project paths.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SETTINGS_NAME = "settings.json"
IMAGE_POLICY_MODES = (
    "main-gallery-count-v1",
    "legacy",
    "generic-gallery-v1",
    "variation-image-v1",
)
DEFAULT_IMAGE_POLICY_MODE = "main-gallery-count-v1"
REQUIRED_SECTIONS = ()
# A minimal store settings file may omit whole sections and individual
# path/encoding keys; these defaults fill only what is absent, so a
# missing optional field is never an error by itself.
DEFAULT_PATHS = {
    "source_dir": "data/input/originals",
    "converted_dir": "data/output/ai-upload",
    "ai_edited_dir": "data/input/ai-edited",
    "final_dir": "data/output/site-ready",
    "color_report": "data/reports/color-report.xlsx",
    "manifest": "data/reports/manifest.json",
    "product_db": "../Common Data/Product Database.xlsx",
    "color_map": "../Common Data/color_mapping.xlsx",
}
DEFAULT_ENCODING = {
    "max_bytes": 102400,
    "quality_start": 88,
    "quality_floor": 30,
    "method": 4,
    "convert_max_side": 1600,
    "blur_radii": [0.8, 1.1, 1.4, 1.7],
}
# Sections only the legacy Luxbaz color workflow consumes.  A generic
# profile (Stage C / C8) must not have to carry Luxbaz color rules in
# its settings just to convert and bind images; the Luxbaz path checks
# these explicitly before touching any image (see processor.process).
# Generic input-image extensions (the tracked settings.json lists the
# same set explicitly); a generic store need not repeat it (C8).
DEFAULT_SUPPORTED_EXTENSIONS = (
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff",
    ".heic", ".heif",
)
LEGACY_COLOR_SECTIONS = (
    "database",
    "color_map",
    "color_rules",
    "color_refs",
    "color_modifiers",
    "color_families",
    "color_space",
)


def deep_merge(base: dict, override: dict) -> dict:
    """Recursively merge ``override`` into ``base`` (mutates and returns base)."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def load_settings(path: Path) -> dict:
    """Load settings.json, then merge settings.local.json on top when present."""
    path = Path(path)
    if not path.exists():
        raise SystemExit("خطا: فایل تنظیمات پیدا نشد؛ هیچ عکسی پردازش نشد. "
                         f"(settings file not found: {path})")
    with path.open(encoding="utf-8") as fh:
        data = json.load(fh)
    local = path.with_name("settings.local.json")
    if local.exists():
        with local.open(encoding="utf-8") as fh:
            deep_merge(data, json.load(fh))
    if not isinstance(data, dict):
        raise SystemExit(
            "خطا: فایل تنظیمات درست نیست؛ هیچ عکسی پردازش نشد. "
            f"(settings file is not a JSON object: {path})"
        )
    for section in ("paths", "files", "encoding"):
        if not isinstance(data.get(section), dict):
            data[section] = {}
    for section in LEGACY_COLOR_SECTIONS:
        data.setdefault(section, {})
    return data


def resolve_path(base_dir: Path, value: str) -> Path:
    """Resolve an absolute/relative, environment-variable and ~ path."""
    path = Path(os.path.expandvars(str(value))).expanduser()
    return path if path.is_absolute() else (base_dir / path)


def ensure_separate_output(source_dir: Path, output_dir: Path, source_label: str, output_label: str) -> None:
    """Refuse to write outputs into the input tree (protects original images)."""
    source = source_dir.resolve()
    output = output_dir.resolve()
    if output == source or source in output.parents:
        raise SystemExit(
            f"refusing to write {output_label} inside {source_label}: "
            f"{output} is inside {source}"
        )


@dataclass(frozen=True)
class Config:
    """Immutable application configuration with resolved paths and settings."""

    base_dir: Path
    settings_file: Path
    settings: dict[str, Any]

    @classmethod
    def load(cls, settings_file: str | Path | None = None, base_dir: str | Path | None = None) -> "Config":
        base = Path(base_dir).resolve() if base_dir is not None else PROJECT_ROOT
        if settings_file is None:
            path = Path(os.environ.get("IMAGE_SETTINGS", str(base / DEFAULT_SETTINGS_NAME)))
        else:
            path = Path(settings_file)
        return cls(base_dir=base, settings_file=path, settings=load_settings(path))

    def with_paths(self, **overrides: str | Path) -> "Config":
        """Return a copy with selected ``paths`` entries overridden."""
        paths = dict(self.settings.get("paths") or {})
        paths.update({key: str(value) for key, value in overrides.items()})
        settings = dict(self.settings)
        settings["paths"] = paths
        return replace(self, settings=settings)

    def with_profile(self, profile_id: str) -> "Config":
        """Return a copy selecting a named image profile (CLI ``--profile``).

        A customer profile (anything but ``luxbaz_handbag``) gets its
        own output paths so stores never mix: ``site-ready-<profile_id>``
        images, ``manifest-<profile_id>.json`` and
        ``color-report-<profile_id>.xlsx``.  Only the shipped default
        path values are suffixed; an explicitly configured custom path
        (settings.local.json / ``with_paths``) is respected as-is.
        """
        section = dict(self.settings.get("image_profile") or {})
        section["profile_id"] = profile_id
        cfg = self.with_sections(image_profile=section)
        if profile_id and profile_id != "luxbaz_handbag":
            paths = dict(cfg.settings.get("paths") or {})
            defaults = {
                "final_dir": f"data/output/site-ready-{profile_id}",
                "manifest": f"data/reports/manifest-{profile_id}.json",
                "color_report":
                    f"data/reports/color-report-{profile_id}.xlsx",
            }
            changed = {}
            for key, value in defaults.items():
                if not paths.get(key) or paths[key] == DEFAULT_PATHS[key]:
                    changed[key] = value
            if changed:
                cfg = cfg.with_paths(**changed)
        return cfg

    def with_sections(self, **sections: dict) -> "Config":
        """Return a copy with whole settings sections replaced (additive helper)."""
        settings = dict(self.settings)
        settings.update(sections)
        return replace(self, settings=settings)

    def path(self, key: str) -> Path:
        value = (self.settings.get("paths") or {}).get(key) or DEFAULT_PATHS.get(key)
        if not value:
            raise SystemExit(
                "خطا: مسیر لازم در تنظیمات نیست؛ هیچ عکسی پردازش نشد. "
                f"(settings paths.{key} is required)"
            )
        return resolve_path(self.base_dir, value)

    # --- resolved locations ---------------------------------------------------
    @property
    def source_dir(self) -> Path:
        return self.path("source_dir")

    @property
    def converted_dir(self) -> Path:
        return self.path("converted_dir")

    @property
    def ai_edited_dir(self) -> Path:
        return self.path("ai_edited_dir")

    @property
    def final_dir(self) -> Path:
        return self.path("final_dir")

    @property
    def color_report_path(self) -> Path:
        return self.path("color_report")

    @property
    def manifest_path(self) -> Path:
        return self.path("manifest")

    @property
    def product_db_path(self) -> Path:
        return self.path("product_db")

    @property
    def color_map_path(self) -> Path:
        return self.path("color_map")

    # --- settings sections ----------------------------------------------------
    @property
    def files(self) -> dict:
        files = dict(self.settings.get("files") or {})
        files.setdefault(
            "supported_extensions", list(DEFAULT_SUPPORTED_EXTENSIONS))
        return files

    @property
    def encoding(self) -> dict:
        merged = dict(DEFAULT_ENCODING)
        merged.update(self.settings.get("encoding") or {})
        return merged

    @property
    def database(self) -> dict:
        return self.settings.get("database") or {}

    @property
    def color_map(self) -> dict:
        return self.settings.get("color_map") or {}

    @property
    def color_rules(self) -> dict:
        return self.settings.get("color_rules") or {}

    @property
    def color_refs(self) -> dict:
        return self.settings.get("color_refs") or {}

    @property
    def color_modifiers(self) -> dict:
        return self.settings.get("color_modifiers") or {}

    @property
    def color_families(self) -> dict:
        return self.settings.get("color_families") or {}

    @property
    def color_space(self) -> dict:
        return self.settings.get("color_space") or {}

    @property
    def color_detection(self) -> dict:
        return self.settings.get("color_detection", {})

    @property
    def color_matching(self) -> dict:
        return self.settings.get("color_matching", {})

    @property
    def allow_fuzzy_match(self) -> bool:
        """Fuzzy workbook lookup is explicit opt-in only (default False)."""
        return (self.settings.get("paths") or {}).get("allow_fuzzy_match") is True

    @property
    def image_policy_mode(self) -> str:
        """``main-gallery-count-v1`` by default; ``legacy`` is opt-in rollback.

        An unknown value is a configuration error raised before processing.
        """
        section = self.settings.get("image_policy") or {}
        mode = section.get("mode", DEFAULT_IMAGE_POLICY_MODE)
        if mode not in IMAGE_POLICY_MODES:
            raise SystemExit(
                f"unknown image_policy.mode: {mode!r} "
                f"(allowed: {', '.join(IMAGE_POLICY_MODES)}); nothing was processed"
            )
        return mode

    @property
    def profile_id(self) -> str:
        """Selected image profile; Luxbaz is the legacy default."""
        section = self.settings.get("image_profile") or {}
        return str(section.get("profile_id") or "luxbaz_handbag")

    @property
    def image_profile(self):
        """Validated ``catalog.images`` profile for this run (Stage C C5).

        Loaded from ``profiles/<profile_id>.json``; the Luxbaz reference
        profile falls back to its built-in definition.  Configuration
        errors raise before any image is processed.
        """
        from .profile import load_image_profile

        section = self.settings.get("image_profile") or {}
        return load_image_profile(
            self.base_dir, self.profile_id, section.get("path") or None
        )

    @property
    def color_name_overrides(self) -> dict:
        """Configured filename label overrides (may be empty; defaults apply)."""
        overrides = (self.settings.get("files") or {}).get("color_name_overrides") or {}
        return {str(k): str(v) for k, v in overrides.items()}
