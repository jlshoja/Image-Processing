# Architecture

## Overview

The application is a Python package (`image_processor`) with a thin CLI entry
point (`process_images.py` and `python -m image_processor`). It implements the
Luxbaz product-image workflow around an external AI editing step:

- **convert** – compress original photos to WebP under 100 KB for AI upload
- **process** – recognize Persian filename labels, color detection/matching and
  final WebP conversion (under 100 KB) in one merged stage for the website

Since v3.0.0 `process` writes directly to `data/output/site-ready/`; the
separate `finalize` stage and `data/output/processed/` intermediate folder were
removed.

There is no GUI framework: user interaction happens through `run.bat` (menu) and
the command-line interface. The application never calls Photoroom or any AI
service; it processes files placed in the configured folders.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `process_images.py` | Backward-compatible launcher; delegates to `image_processor.cli.main`. |
| `image_processor/__main__.py` | Enables `python -m image_processor`. |
| `image_processor/__init__.py` | Registers HEIF/HEIC support (`pillow-heif`) and package version. |
| `image_processor/cli.py` | Parses `convert` / `process [--reprocess] [--profile <id>]`, loads `Config`, returns exit `1` when a product was held, configures logging, prints usage and runs the chosen workflow. |
| `image_processor/config.py` | Loads `settings.json` + merges `settings.local.json`, validates required sections, resolves all paths, provides immutable `Config` and output-safety check. |
| `image_processor/logging_setup.py` | Configures console logging (UTF-8 safe for Persian/Arabic names on Windows). |
| `image_processor/text.py` | Persian/Arabic normalization, digit normalization, product code normalization, slug generation, trailing count removal, featured-name detection (used by product-DB color resolution). |
| `image_processor/naming.py` | Persian filename label parsing: spacing-tolerant color lookup via `color_mapping.xlsx`, view-label table (Front/Side/Back/Top/Main/Gallery_01), config-driven filename overrides (`files.color_name_overrides`, built-in Nescafe defaults), standardized `ProductCode_Color_View` stem builder, strict reporting of unlisted Persian labels. |
| `image_processor/color_math.py` | RGB/hex conversion, HSV conversion, Lab conversion, `color_distance` and `identity_distance` using settings weights. |
| `image_processor/color_detection.py` | Downscaled image loading for color analysis, background estimation, object pixel masking, dominant object color, HSV rule-based color naming. |
| `image_processor/color_naming.py` | Color reference/modifier resolution, canonical color names, color clustering, Hungarian assignment, per-product color assignment. |
| `image_processor/database.py` | Locating input workbooks, reading the product database and color-mapping Excel files, resolving Persian color names to English names; `load_color_entries` returns original mapping (Persian, English) pairs for filename lookup. |
| `image_processor/manifest.py` | Load/save `manifest.json` atomically, source keys relative to the AI-edited folder, manifest record listing. |
| `image_processor/report.py` | Writes the Excel color report (`detected` and `missing` sheets). |
| `image_processor/converter.py` | Shared WebP conversion engine: quality search/blur fallback, collision-safe naming, temp-file atomic writes, `validate_webp`. Used by `convert` and by `process` for final site-ready output. |
| `image_processor/image_policy.py` | Pure `main-gallery-count-v1` helpers: effective-layout union by output path (existing files + manifest + planned outputs), `Main`/`Gallery_01` counting, held verdict and exact held-row wording. |
| `image_processor/profile.py` | Stage C C5 profile loading/validation (`profiles/<id>.json`, `catalog.images` subset), named policies (`main-gallery-count-v1`, `legacy`, `generic-gallery-v1`, `variation-image-v1`), profile input-label parsing, filename-template rendering, role-count violations and manifest role/binding. A fresh profile inherits no Luxbaz defaults. |
| `image_processor/processor.py` | Merged process workflow: AI-edited source discovery, manifest resume, Persian filename parsing, filename-color priority, automatic color detection/assignment fallback, standardized naming with duplicate suffixes, WebP conversion + validation into `site-ready/`, report generation. |

## Component relationships

```
run.bat / CLI
     │
     ▼
   cli.py ──► config.py (Config)
     │
     ├──► converter.py ──► config.py
     │      (convert, validate_webp)
     │
     └──► processor.py ──► naming.py
                │
                ├──► database.py ──► color_naming.py ──► color_math.py
                ├──► color_detection.py ────────────────┘
                ├──► converter.py
                ├──► manifest.py
                ├──► report.py
                └──► text.py
```

Processing modules never print directly; they use `logging` (configured in
`logging_setup.py` by `cli.py`). Settings values and paths are passed through
an explicit `Config` object rather than module-level globals.

## Configuration and paths

- `settings.json` holds shared settings (committed):
  - `paths.source_dir` → `data/input/originals`
  - `paths.converted_dir` → `data/output/ai-upload`
  - `paths.ai_edited_dir` → `data/input/ai-edited`
  - `paths.final_dir` → `data/output/site-ready`
  - `paths.color_report` → `data/reports/color-report.xlsx`
  - `paths.manifest` → `data/reports/manifest.json`
  - `paths.product_db` → `../Common Data/Product Database.xlsx` and
    `paths.color_map` → `../Common Data/color_mapping.xlsx` (exact paths;
    `paths.allow_fuzzy_match` defaults to `false`, opt-in `true` warns with
    both filenames)
  - `database.code_column = 1`, `database.color_column = 14` are fallbacks
    only; header names are matched first
  - `image_policy.mode` defaults to `main-gallery-count-v1` (also when the
    section is absent); `legacy` is the explicit opt-in rollback; unknown
    values fail before processing
- `settings.local.json` (next to the settings file, gitignored) is deep-merged
  on top, typically overriding `paths.product_db` and `paths.color_map`.
- `IMAGE_SETTINGS` optionally selects another settings file.
- Required sections are validated on load (`paths`, `files`, `encoding`,
  `database`, `color_map`, `color_rules`, `color_refs`, `color_modifiers`,
  `color_families`, `color_space`); `color_detection` and `color_matching`
  sections have built-in defaults.
- `Config` is frozen and exposes resolved paths (`source_dir`, `converted_dir`,
  `ai_edited_dir`, `final_dir`, `color_report_path`, `manifest_path`,
  `product_db_path`, `color_map_path`). No module hardcodes directory names.
- `ensure_separate_output` refuses to run a workflow when its output directory
  is its input directory or lies inside it, protecting original images.

## Design decisions

- **Incremental package extraction instead of a rewrite.** Existing color
  detection/matching algorithms and thresholds were preserved; the automatic
  method is still the fallback when no Persian color is present in a filename.
- **Merged final stage (v3.0.0).** `process` parses Persian labels, assigns
  colors and writes validated WebP under 100 KB directly to `site-ready/`.
  Original AI-edited files remain untouched, so outputs can always be
  regenerated; the separate `processed/` intermediate copy and `finalize` stage
  were removed.
- **Shared conversion engine.** `convert` and `process` both use the same
  tested WebP compression pipeline; `process` additionally validates each
  written WebP before atomically moving it into place.
- **Explicit configuration injection.** Functions receive `Config` instead of
  importing mutable module globals, making tests isolated and configuration
  changes traceable.
- **No unnecessary dependencies.** Only `numpy`, `openpyxl`, `Pillow` and
  `pillow-heif` are required; no new runtime dependencies were added.
- **Single-purpose modules.** Filename label parsing (`naming.py`), color
  detection, color naming and conversion are separate and independently
  testable.
- **Backward-compatible entry points.** `python process_images.py ...` and
  `run.bat` continue to work; `python -m image_processor ...` is the preferred
  form.
- **Count-policy preflight (Stage B, D-006/D-007).** `process` plans every
  pending item of a product (color, token, output path) before writing,
  preflights the effective layout, and only then converts. Held products
  get no writes and one `held:` row in the report `missing` sheet; the run
  exits `1`. `--reprocess` replaces outputs in place and reports stale
  outputs instead of deleting them.
- **Profile-driven images (Stage C C5).** `process` dispatches on the
  selected profile: `luxbaz_handbag` runs the unchanged color workflow;
  generic/variation profiles skip the product database and color mapping,
  take labels/roles/template/holds from the profile, reuse the same WebP
  conversion and manifest resume, and add `profile_id` / `image_policy` /
  `role` / `binding` to manifest entries additively. Stage C C8 ran the
  accessories/shoes dry scenarios end to end, aligned `example_shoes`
  to colour-only binding (the Import Builder selector) and made the
  Luxbaz colour settings sections legacy-only requirements.
- **Testability.** Unit tests cover text normalization, filename labels,
  color matching, compression, database parsing, the merged process workflow,
  WebP validation and path safety; tests use a temporary `Config` instead of
  mutating globals.
