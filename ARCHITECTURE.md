# Architecture

## Overview

The application is a Python package (`image_processor`) with a thin CLI entry
point (`process_images.py` and `python -m image_processor`). It implements two
independent workflows over a shared configuration and image/color library:

- **convert** – WebP compression pipeline (`converter.py`)
- **process** – product-color detection and renaming pipeline (`processor.py`)

There is no GUI framework: user interaction happens through `run.bat` (menu) and
the command-line interface.

## Module responsibilities

| Module | Responsibility |
| --- | --- |
| `process_images.py` | Backward-compatible launcher; delegates to `image_processor.cli.main`. |
| `image_processor/__main__.py` | Enables `python -m image_processor`. |
| `image_processor/cli.py` | Parses `convert` / `process`, loads `Config`, configures logging, prints usage and runs the chosen workflow. |
| `image_processor/config.py` | Loads `settings.json` + merges `settings.local.json`, validates required sections, resolves all paths, provides immutable `Config` and output-safety check. |
| `image_processor/logging_setup.py` | Configures console logging (UTF-8 safe for Persian/Arabic names on Windows). |
| `image_processor/text.py` | Persian/Arabic normalization, digit normalization, product code normalization, slug generation, trailing count removal, featured-name detection. |
| `image_processor/color_math.py` | RGB/hex conversion, HSV conversion, Lab conversion, `color_distance` and `identity_distance` using settings weights. |
| `image_processor/color_detection.py` | Downscaled image loading for color analysis, background estimation, object pixel masking, dominant object color, HSV rule-based color naming. |
| `image_processor/color_naming.py` | Color reference/modifier resolution, canonical color names, color clustering, Hungarian assignment, per-product color assignment. |
| `image_processor/database.py` | Locating input workbooks, reading the product database and color-mapping Excel files, resolving Persian color names to English names. |
| `image_processor/manifest.py` | Load/save `manifest.json` atomically, source keys relative to the Photoroom folder, manifest record listing. |
| `image_processor/report.py` | Writes the Excel color report (`detected` and `missing` sheets). |
| `image_processor/converter.py` | Convert workflow: source discovery, image preparation, WebP quality search/blur fallback, collision-safe output naming, temp-file writes. |
| `image_processor/processor.py` | Process workflow: source discovery, manifest resume, color detection/assignment, product naming, copying files unchanged, report generation. |

## Component relationships

```
run.bat / CLI
     │
     ▼
   cli.py ──► config.py (Config)
     │
     ├──► converter.py ──► config.py
     │
     └──► processor.py ──► database.py ──► color_naming.py ──► color_math.py
                │                                ▲
                ├──► color_detection.py ─────────┘
                ├──► manifest.py
                ├──► report.py
                └──► text.py
```

Processing modules never print directly; they use `logging` (configured in
`logging_setup.py` by `cli.py`). Settings values and paths are passed through
an explicit `Config` object rather than module-level globals.

## Configuration and paths

- `settings.json` holds shared settings (committed).
- `settings.local.json` (next to the settings file, gitignored) is deep-merged
  on top, typically overriding `paths.product_db` and `paths.color_map`.
- `IMAGE_SETTINGS` optionally selects another settings file.
- Required sections are validated on load (`paths`, `files`, `encoding`,
  `database`, `color_map`, `color_rules`, `color_refs`, `color_modifiers`,
  `color_families`, `color_space`); `color_detection` and `color_matching`
  sections have built-in defaults.
- `Config` is frozen and exposes resolved paths (`source_dir`, `converted_dir`,
  `photoroom_dir`, `output_dir`, `color_report_path`, `manifest_path`,
  `product_db_path`, `color_map_path`). No module hardcodes directory names.
- `ensure_separate_output` refuses to run a workflow when its output directory
  is the input directory or lies inside it, protecting original images.

## Design decisions

- **Incremental package extraction instead of a rewrite.** All existing
  processing algorithms, thresholds, naming rules, report format and manifest
  format were preserved verbatim; only organization, configuration handling,
  logging, error paths and documentation changed.
- **Explicit configuration injection.** Functions receive `Config` instead of
  importing mutable module globals, making tests isolated and configuration
  changes traceable.
- **No unnecessary dependencies.** Only `numpy`, `openpyxl`, `Pillow` and
  `pillow-heif` are required; no new runtime dependencies were added.
- **Single-purpose modules.** Color math, color detection and color naming are
  separate because they have distinct inputs and can be tested independently.
- **Backward-compatible entry points.** `python process_images.py ...` and
  `run.bat` continue to work; `python -m image_processor ...` is the preferred
  form.
- **Testability.** Unit tests cover text normalization, color matching,
  compression, database parsing and the complete process workflow; tests use a
  temporary `Config` instead of mutating module globals.
