# Changelog

## 2027-01-01 — Stage 2: per-customer paths, front+side images

- Customer profiles write `site-ready-<profile_id>/`,
  `manifest-<profile_id>.json` and `color-report-<profile_id>.xlsx`
  (default paths only; custom configured paths respected, Luxbaz
  unchanged).
- Front + side of one colour: one variation image (Front), the rest
  gallery in the manifest; no ambiguity hold.

## Unreleased — 2026-12-31 — minimal model / declared-image holds

- Backup first: `backups/product-image-processor-before-minimal-model-20261231`
  (47 files; no secrets, `.git`, caches, image data or outputs). No file
  on the PC had been changed before the backup.
- A product with no declared image (absent/empty folder, or no
  `ai-edited` folder) passes without error and is built without an
  image downstream; only a policy-required image (role `min`, Luxbaz
  `Main`) errors when undeclared, and absent optional images never hold.
- A declared image that is missing, corrupt or unbindable to its
  variation combination now gets a clear `held:` report row (simple
  Persian for the operator) and exit code 1 for that product, while
  other products continue and healthy outputs stay; a rerun completes
  only what is left (corrupt/deleted outputs regenerate from their
  source, healthy outputs are never rewritten, a `--reprocess` failure
  keeps the previous healthy output/entry without a hold).
  Manifest-declared images with source and output both gone stay
  declared and held on every rerun instead of being silently dropped.
- Manifest and report are written atomically; a corrupt/truncated
  manifest stops before processing with a simple Persian error and is
  left untouched. Report write failure now returns exit code 1.
- Missing optional fields are not errors: minimal Excel without a
  color column/cell, partial `database`/`color_map` config, sheet-name
  fallback for single-sheet workbooks, absent settings
  sections/path/encoding keys (defaults), absent profile optional
  fields (single-string selector, `[...]` template segments), and
  legacy manifest entries without role/binding/profile fields.
  A declared `binding_selector` without `attribute_values` is now a
  clear configuration error for both generic policies.
- Fresh-store profiles verified with synthetic data: mobile
  model+capacity and bag color bind each variation image to its own
  combination without needing another category's attribute.
- 17 new tests (`tests/test_declared_images.py`); one C5 expectation
  updated to the declared-image hold rule: 170 tests in total.

## Unreleased — 2026-12-31 — run.bat profile-selection menu

- `run.bat` keeps the legacy main menu (1 convert, 2 process, 3 exit);
  choosing process now opens a profile menu: default / legacy Luxbaz
  (no `--profile` flag, CLI default `luxbaz_handbag`), `luxbaz_handbag`,
  `example_shoes`, `example_accessories`, a custom profile name
  (`profiles/<name>.json` must exist, `[A-Za-z0-9_-]` only), or back.
- The CLI has no dry-run flag, so before writing anything the launcher
  shows the selected profile and exact command and requires Y/N
  confirmation; N, an invalid custom name and a missing custom profile
  file all return to the profile menu without processing.
- Extra arguments to `run.bat` (e.g. `--reprocess`) are forwarded to the
  Python command; `--profile` is chosen in the menu, not passed through.
- 8 new static menu checks (`tests/test_run_bat.py`, `pathlib` paths,
  no shell): 153 tests in total. No Python behaviour changed.

## Unreleased — 2026-12-31 — Stage C C8: end-to-end dry scenarios

- Scenario A (mobile accessories) and scenario B (shoes, colour+size
  product) run dry through `process` with synthetic images; the
  `luxbaz_handbag` profile is the regression freeze (policy, template,
  selector and Main/Gallery_01 role counts unchanged).
- Leak fix: `example_shoes` now binds photos by colour only
  (`binding_selector: ["color"]`, profile revision 2, template
  `{sku}_{color}_{view}.webp`), matching Import Builder, so one colour
  photo serves every size; a synthetic colour+size selector still
  rejects a missing size label.
- Leak fix: a generic profile's `settings.json` needs only
  `paths`/`files`/`encoding` (supported extensions default in code);
  the Luxbaz colour sections are required only by the Luxbaz workflow,
  which now refuses clearly before touching any image when they are
  absent.
- Registered limitations: the Excel report schema and the empty
  legacy manifest colour fields stay Luxbaz-shaped (the manifest
  role/binding is the generic contract); the default profile remains
  `luxbaz_handbag`, so a new store selects `--profile` explicitly;
  input labels must be enumerated in the profile `attribute_values`.
- 4 new tests (`tests/test_stage_c_c8.py`, `pathlib` paths):
  145 passed (141 pre-C8 tests green, C5 shoe expectations updated to
  colour-only binding).

## Unreleased — 2026-12-31 — Stage C C5: profile-driven images

### Added

- `image_processor/profile.py` and `profiles/` (`luxbaz_handbag`,
  `example_shoes`, `example_accessories`): image role, filename template,
  input labels (`attribute_values`, `view_labels`) and named image policy
  come from the selected profile (`--profile <profile_id>` or
  `image_profile.profile_id` in settings; default `luxbaz_handbag`).
- Named policies `generic-gallery-v1` (product/gallery images, optional
  variation binding such as model) and `variation-image-v1` (every image
  bound to an arbitrary variation combination such as color+size), with
  profile role counts (`min` / `max` / `per_binding_max`) enforced as
  per-product holds. No mandatory color name and no Luxbaz `Main` rule
  outside the Luxbaz profile; no product database or color mapping is
  consulted for generic profiles.
- Manifest entries additively carry `profile_id`, `image_policy`, `role`
  and `binding` (product/gallery/variation + attributes), plus `alt_text` /
  `title` when the profile defines templates. Existing fields and the
  generic WebP conversion are unchanged; current consumers ignore the new
  fields.
- 8 new tests (`tests/test_stage_c_c5.py`, `pathlib` paths): 141 passed
  (133 Stage B tests unchanged and green, Luxbaz behaviour unchanged).

## 3.0.0 — 2026-12-27 — Merge process + finalize and Persian filename standard

### Summary

Merged the old `process` (naming) and `finalize` (WebP conversion) stages into
one `process` stage that writes final standardized WebP files directly to
`data/output/site-ready/`. Added Persian filename label parsing (colors and
image views) with standardized English filenames.

### Added

- `image_processor/naming.py`: Persian color lookup from `color_mapping.xlsx`
  (spacing/ZWNJ variations accepted automatically, other variations reported),
  view-label recognition (`Front`, `Side`, `Back`, `Top`, `Top_01`, `Top_02`,
  `Main`, `Gallery_01`), `Nescafe` / `Dark_Nescafe` filename overrides,
  standardized stem builder `ProductCode_Color[_View][_NN]`.
- `database.load_color_entries` returning original (Persian, English) pairs
  without slugifying; the `Color code` column is not used in filenames.
- `converter.validate_webp` (format check + full decode) applied to every
  processed output before atomic rename.
- Duplicate label handling with `_02`, `_03`, … suffixes.
- Tests for naming/parsing rules, merged workflow, Nescafe overrides,
  duplicate suffixes, unrecognized labels and WebP validation (87 tests).

### Changed

- `process` now converts to WebP under 100 KB (shared compression engine,
  max side 1600 px, quality 88→30 + blur fallback) directly into
  `data/output/site-ready/<code>/`. The old `processed/` intermediate folder
  and `finalize` command/menu entry were removed.
- `settings.json`: removed `paths.output_dir`; `paths.manifest` moved to
  `data/reports/manifest.json`; corrected fallback `database.color_column` to 15.
- Filename color priority: Persian color in filename → mapping English name;
  otherwise the existing automatic color detection method is used unchanged.
- `run.bat`, README, ARCHITECTURE, WORKFLOW, HANDOFF updated for the two-stage
  workflow.
- Package version bumped to 3.0.0.

## 2.1.0 — 2026-12-24 — Align workflow with real AI-editing pipeline

### Summary

Updated the application and folder structure to match the real workflow:
original photos → WebP under 100 KB → external AI editing → color naming →
WebP under 100 KB for the website.

### Added

- `finalize` workflow and CLI mode (`python -m image_processor finalize`) that
  converts processed images to WebP under 100 KB in `data/output/site-ready/`
  preserving product-code folders and color-based names.
- `finalize` menu option (option 3) in `run.bat`; menu labels now show all
  input/output folders.
- `paths.final_dir` setting (`data/output/site-ready`).
- `find_processed_sources` and shared conversion tree logic in `converter.py`.
- Tests for finalize conversion, size limit, format, intermediate preservation
  and output-inside-input protection (43 tests total).

### Changed

- Renamed folder `data/input/photoroom` → `data/input/ai-edited` and config key
  `paths.photoroom_dir` → `paths.ai_edited_dir`; renamed processor helper to
  `find_ai_edited_sources`.
- Renamed stage-1 output `data/output/converted` → `data/output/ai-upload`
  (config key `paths.converted_dir` kept, now points to `data/output/ai-upload`).
- Updated README, ARCHITECTURE, WORKFLOW docs and CLI usage for the three-stage
  workflow.
- Migrated existing data (191 AI-edited images, 1 converted image) with
  count/SHA-256 verification; existing manifest remained valid.

### Removed

- Photoroom terminology from code, configuration, documentation and UI.

### Fixed

- `convert` and `finalize` now create their target folders even when there are
  no source images, so `data/output/site-ready/` exists immediately.
- Added a test for empty `finalize` folder creation (44 tests total).

## 2.0.0 — 2026-12-24 — Codebase refactor and workflow cleanup

### Summary

Refactored the single-file script into a modular package while preserving all
existing image processing algorithms, thresholds, naming rules and outputs.

### Added

- `image_processor/` package with focused modules: `config`, `logging_setup`,
  `text`, `color_math`, `color_detection`, `color_naming`, `database`,
  `manifest`, `report`, `converter`, `processor`, `cli`, `__main__`.
- `python -m image_processor [convert|process]` entry point (existing
  `python process_images.py ...` remains supported).
- Central `Config` object with resolved paths and output-inside-input safety
  check (`ensure_separate_output`).
- Structured console logging replacing scattered `print` calls.
- Organized workflow directories: `data/input/originals`,
  `data/input/photoroom`, `data/output/converted`, `data/output/processed`,
  `data/reports/color-report.xlsx`.
- `settings.local.json.example` sample for machine-specific Excel paths.
- Documentation: `README.md` (rewritten), `ARCHITECTURE.md`, `WORKFLOW.md`,
  this `CHANGELOG.md`.
- Split test suite under `tests/` (40 tests) covering text helpers, color
  detection/matching, compression, database parsing, workflow idempotency,
  error handling, path safety and default directory layout.

### Changed

- `settings.json`: default paths point to the new `data/` structure; manifest
  path is now a full path (`data/output/processed/manifest.json`).
- `run.bat`: clearer labels showing input/output folders; invokes
  `python -m image_processor`.
- Existing data directories were migrated (verified by count and SHA-256 hash)
  without modifying any image bytes.
- `.gitignore` expanded to ignore all image/media files, the `data/` workspace,
  generated reports, environment/caches, temp files and Excel lock files.

### Removed

- Monolithic logic in `process_images.py` (now a thin compatibility wrapper).
- Unused legacy helpers `pick_color` and `nearest_allowed` (no longer used by
  the runtime color-assignment workflow; behavior covered via `assign_colors`
  and detection tests).
- Obsolete `color_rules` keys (`background_max_s`, `background_min_v`,
  `highlight_max_v`, `fallback_max_v`, `fallback_min_s`, `fallback_min_v`) and
  unused `color_matching.neutral_penalty_per_chroma`.
- Obsolete empty directories (`AI Edited Images/`, `files/`, `Temp/`) and
  development clutter (`.pytest_cache/`, `__pycache__/`, root `__init__.py`,
  root `conftest.py`, stale Excel lock file `~$color.xlsx`).
- Old root test file `test_process_images.py` (replaced by `tests/`).

### Behavior notes

- Image processing algorithms and quality settings were not changed.
- Product outputs and manifest format are unchanged; existing outputs remain
  compatible.
- Folder names for inputs/outputs/report changed to the organized `data/` tree
  (old names remain ignored in `.gitignore`).
- No runtime dependencies were added or removed.
