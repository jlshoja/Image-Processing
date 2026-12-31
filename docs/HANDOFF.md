# HANDOFF — Project State & Continuation Guide

> **For a new AI chat/session:** read this file (`docs/HANDOFF.md`) first,
> then `../AGENTS.md` (mandatory Git/branch workflow) and `WORKFLOW.md`
> (detailed pipeline, in this `docs/` folder).
> Ask the user to share this file's path or paste its contents if the new chat
> cannot access the repository.

Last updated: 2026-12-31 (Stage C C8 end-to-end dry scenarios; C5 profile-driven images)

---

## 1. Current project status

- **Version:** 3.0.0 (merged process + finalize; Persian filename standard).
- **Branch:** Stage B changes are in the working tree, **not yet committed**
  (baseline `main` @ `d5f023a`); see `REFACTORING_CHANGELOG.md` for the exact
  owner git steps (baseline tag, `refactor/image-processing-stage-b` branch).
- **Remote:** `origin` → `https://github.com/jlshoja/Image-Processing`.
- **Tests:** 145 passing on the agent VM (`python -m pytest -q`; 133 Stage B + 8 Stage C C5 + 4 Stage C C8),
  verified on the agent VM, **not yet run on this PC**.
- **Backup:** `backup/pre-refactoring-2026-12-24` (commit `333af74`) intact.

### Git history (recent)

```
(see `git log --oneline -10`; v3.0.0 was merged from feature/merge-process-finalize)
105d792 Merge branch 'bugfix/create-empty-output-folders'
9cac10a Create convert and finalize output folders even with no source images
02ffe01 Merge branch 'refactor/modular-architecture'
14c0ac7 Align workflow with AI pipeline: ai-edited input, finalize stage for site-ready WebP
a187d3e Refactor into modular package, reorganize workflow directories and docs
```

---

## 2. Actual workflow (v3.0.0 — two stages)

```
data/input/originals/                original product photos (never modified)
        │  python -m image_processor convert
        ▼
data/output/ai-upload/               WebP < 100 KB, ready to upload to external AI
        │  external AI editing (outside this app)
        ▼
data/input/ai-edited/<product-code>/  AI-edited results with Persian filename labels
        │  python -m image_processor process
        ▼
data/output/site-ready/<product-code>/
    final validated WebP < 100 KB: ProductCode_Color[_View][_NN].webp
```

The old `processed/` intermediate folder and `finalize` command were removed.
`process` now parses Persian filename labels, matches color, converts to WebP
and validates the file in one pass.

Supporting outputs:

- `data/reports/color-report.xlsx` — generated color report (`detected` and `missing` sheets).
- `data/reports/manifest.json` — resume/idempotency manifest.
- `run.bat` — interactive menu with 2 stages (`convert`, `process`).

### Commands

```bash
python -m image_processor convert
python -m image_processor process
python -m image_processor process --reprocess   # rerun recorded sources in place
python -m image_processor process --profile example_shoes  # Stage C C5 profile
# backward-compatible entry point:
python process_images.py convert|process
# tests:
python -m pytest -q
```

---

## 3. Persian filename standard (implemented)

Filename format:
- With view: `ProductCode_Color_ImageType.webp`
- Without view: `ProductCode_Color.webp`
- Duplicates: `_02`, `_03`, …

Rules:
- Product code = parent folder name in `ai-edited/`.
- Color priority:
  1. Persian color in filename → look up exact entry in `color_mapping.xlsx`,
     use mapping English name (spaces → `_`). `Café au Lait (Nescafé)` →
     `Nescafe`; `Dark Café au Lait (Nescafé)` → `Dark_Nescafe`. Color code
     column is NOT used in filenames.
  2. No Persian color in filename → existing automatic color detection method.
- Spacing / ZWNJ variations are accepted automatically (no question).
- Other spelling variants (e.g. `سرمه ای` vs mapping `سورمه ای`, Arabic `ي/ك`)
  are NOT silently corrected: logged in `missing` sheet as
  `unrecognized Persian label`, file skipped, ask the user.
- View labels: `جلو`/`نمای جلو`→Front; `بغل`/`نمای بغل`/`جانبی`/`نمای جانبی`→Side;
  `پشت`/`نمای پشت`→Back; `بالا`/`نمای بالا`→Top; `بالا ۱`/`بالا 1`→Top_01;
  `بالا ۲`/`بالا 2`→Top_02; `شاخص ۱`/`شاخص 1`→Main; `شاخص ۲`/`شاخص 2`→Gallery_01.
  No view label → no view suffix. Persian and English digits are equivalent;
  spacing before numbers optional.
- All final outputs are real WebP under 100 KB, written to `site-ready/`;
  original AI-edited files remain untouched.

---

## 4. Required inputs

### Images
- Stage 1 (`convert`): `data/input/originals/**` with extensions
  `.jpg .jpeg .png .webp .bmp .tif .tiff .heic .heif`.
- Stage 2 (`process`): `data/input/ai-edited/<product-code>/<Persian-name>.<ext>`.
  - Folder name must match a product code in the product database.
  - Images directly inside `ai-edited/` (no code folder) are skipped.

### Excel files (required for `process`)
Paths live in gitignored `settings.local.json` (`settings.local.json.example` is
the template):

- `product_db`: `E:\Luxbaz\All Codes\Projects\woocommerce-product-import-suite\Common Data\Product Database.xlsx`
  - Sheet 1, header row 1; product code column 1 (`کد محصول`), color column 14 (`رنگ`); headers are matched first, columns 1/14 are the fallback.
  - Persian colors separated by `| , ، ; ؛` or newline; counts like `آبی ۱` ignored.
- `color_map`: `E:\Luxbaz\All Codes\Projects\woocommerce-product-import-suite\Common Data\color_mapping.xlsx`
  - Columns: `Persian`, `English`, `Color code` (74 color rows).
  - English display names are used for filenames; `Color code` is unused there.

`process` stops before touching images if either file is missing. Lookup is
exact by default (`paths.allow_fuzzy_match = false` in tracked
`settings.json`, which also carries the exact `../Common Data/...` paths);
fuzzy matching is explicit opt-in and warns with both filenames.

**Image policy:** `image_policy.mode` defaults to `main-gallery-count-v1`:
exactly one `Main` and zero or one `Gallery_01` per product over the
effective layout (existing files + manifest + planned outputs, union by
output path). Violations hold the product (no writes, one `held:` row in
the report `missing` sheet, other products continue, exit code `1`);
missing `Gallery_01` never holds. `legacy` is the explicit opt-in rollback.
Filename overrides are config-driven (`files.color_name_overrides`, same
Nescafe defaults); the Nescafe family stays `coffee` (D-002).

---

## 5. Key settings

`settings.json` (tracked, shared):
- paths: `source_dir` originals, `converted_dir` ai-upload, `ai_edited_dir`
  ai-edited, `final_dir` site-ready, `color_report` data/reports/color-report.xlsx,
  `manifest` data/reports/manifest.json.
- `encoding`: `max_bytes` 102400 (100 KB), quality 88→30, WebP method 4,
  `convert_max_side` 1600, blur radii fallback.
- color rules/refs/modifiers/families, database and color-map column config.

`settings.local.json` (local only, must keep): absolute Excel paths.
`IMAGE_SETTINGS` env var can point to an alternate settings file.

---

## 6. Code structure (`image_processor/`)

| Module | Role |
|---|---|
| `cli.py` | `convert` / `process [--reprocess]` dispatch, usage, held exit code |
| `image_policy.py` | `main-gallery-count-v1` effective-layout counting + held verdict |
| `config.py` | settings load + local merge, immutable `Config`, path safety |
| `converter.py` | shared WebP engine; `convert` (originals → ai-upload), `validate_webp`; final output conversion used by `process` |
| `processor.py` | merged `process` workflow: manifest resume, Persian label parsing, DB/color matching, auto detection fallback, standardized naming, WebP conversion + validation to site-ready, report |
| `naming.py` | Persian filename label parsing (colors, views, Nescafe overrides, stem builder) |
| `database.py` | Excel reader/locator, Persian→English color resolution, original mapping entries |
| `color_detection.py` / `color_math.py` / `color_naming.py` | pixel analysis, Lab/HSV distance, clustering + assignment |
| `manifest.py` | atomic manifest load/save, keys relative to `ai_edited_dir` |
| `report.py` | writes `color-report.xlsx` |
| `text.py`, `logging_setup.py` | normalization helpers, UTF-8 console logging |

Design docs: `ARCHITECTURE.md` and `WORKFLOW.md` (in this `docs/` folder),
`../CHANGELOG.md`, `../README.md`.

---

## 7. Current data state

- `data/input/ai-edited/BA-1442/` contains the user's 8 PNG images (Persian
  labels) — originals untouched.
- `data/output/site-ready/BA-1442/` contains the 8 standardized WebP outputs:
  - `BA-1442_Pistachio_Green.webp`
  - `BA-1442_Navy_Blue_Gallery_01.webp`
  - `BA-1442_Brown_Side.webp`
  - `BA-1442_Brown_Back.webp`
  - `BA-1442_Brown.webp`
  - `BA-1442_Black_Main.webp`
  - `BA-1442_Mocha.webp` (user confirmed color label is intentional)
  - `BA-1442_Cream.webp`
- `data/reports/manifest.json` and `color-report.xlsx` updated for the 8 images.
- Legacy empty `data/output/processed/` may still exist locally (unused); `data/`
  and `settings.local.json` are gitignored and must not be deleted.
- Sibling `..\telegram_product_images\images\` holds 781 raw images
  (772 HEIC, 8 JPG, 1 WebP) — untouched.

---

## 8. Git/agent rules

Follow `../AGENTS.md`:
1. Check `git status`, current branch, `git log -1`.
2. Never develop directly on `main`/`master`; create `feature/...` or `bugfix/...` branch.
3. Commit logical changes, run `python -m pytest -q`, push, then merge to `main` and push `main`.
4. Do not delete branches or force-push without explicit confirmation.
5. Ask before deleting/moving user images.

---

## 9. How to start a new chat

Give the new chat this prompt:

> Read `docs/HANDOFF.md` first, then `AGENTS.md` and `docs/WORKFLOW.md`. Check git status/branch.
> Continue the Luxbaz Image Processing project from the state described there.
> Ask before deleting/moving any user images.

Include the repository path:
`E:\Luxbaz\All Codes\Projects\woocommerce-product-import-suite\product-image-processor`.
