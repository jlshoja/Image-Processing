# HANDOFF — Project State & Continuation Guide

> **For a new AI chat/session:** read this file first, then `AGENTS.md`
> (mandatory Git/branch workflow) and `WORKFLOW.md` (detailed pipeline).
> Ask the user to share this file's path or paste its contents if the new chat
> cannot access the repository.

Last updated: 2026-12-27

---

## 1. Current project status

- **Branch:** `main` (clean working tree, synced with `origin/main`).
- **Latest merge commit:** `105d792` — merge `bugfix/create-empty-output-folders`.
- **Remote:** `origin` → `https://github.com/jlshoja/Image-Processing`.
- **Tests:** 44 passing (`python -m pytest -q`).
- **Backup:** `backup/pre-refactoring-2026-12-24` (commit `333af74`) remains intact.
- **Data folders:** all present under `data/` but currently **empty** except
  `data/reports/color-report.xlsx`. `data/output/site-ready/` now exists even
  when empty.

### Git history (recent)

```
105d792 Merge branch 'bugfix/create-empty-output-folders'
9cac10a Create convert and finalize output folders even with no source images
02ffe01 Merge branch 'refactor/modular-architecture'
14c0ac7 Align workflow with AI pipeline: ai-edited input, finalize stage for site-ready WebP
a187d3e Refactor into modular package, reorganize workflow directories and docs
333af74 Backup pre-refactoring project state
51f4ea0 Color naming: cluster photos, assign distinct product colors, robust neutral/colored matching
```

---

## 2. Actual workflow

```
data/input/originals/                original product photos (never modified)
        │  python -m image_processor convert
        ▼
data/output/ai-upload/               WebP < 100 KB, ready to upload to external AI
        │  external AI editing (outside this app)
        ▼
data/input/ai-edited/<product-code>/  AI-edited results (folder renamed from photoroom)
        │  python -m image_processor process
        ▼
data/output/processed/<product-code>/ color-matched, renamed copies + manifest.json
        │  python -m image_processor finalize
        ▼
data/output/site-ready/<product-code>/ WebP < 100 KB ready for the website
```

Supporting outputs:

- `data/reports/color-report.xlsx` — generated color report (`detected` and `missing` sheets).
- `data/output/processed/manifest.json` — resume/idempotency manifest.
- `run.bat` — interactive menu with the 3 stages.

### Commands

```bash
python -m image_processor convert
python -m image_processor process
python -m image_processor finalize
# backward-compatible entry point:
python process_images.py convert|process|finalize
# tests:
python -m pytest -q
```

---

## 3. Required inputs

### Images
- Stage 1 (`convert`): `data/input/originals/**` with extensions
  `.jpg .jpeg .png .webp .bmp .tif .tiff .heic .heif`.
- Stage 2 (`process`): `data/input/ai-edited/<product-code>/<name>.<ext>`.
  - Folder name must match a product code in the product database.
  - Images directly inside `ai-edited/` (no code folder) are skipped.
  - Filename tokens `main`, `featured`, `hero`, `primary` mark the featured
    image → `<code>-<color>-main.ext`; others → `<code>-<color>-01.ext`, etc.
- Stage 3 (`finalize`): no manual input; reads `data/output/processed/`.

### Excel files (required for `process`)
Paths live in gitignored `settings.local.json` (`settings.local.json.example` is
the template):

- `product_db`: `E:\Luxbaz\All Codes\Projects\01-New_Luxbaz_Product\Common Data\Product Database.xlsx`
  - Sheet 1, header row 1; product code column 2 (`کد محصول`), color column 16 (`رنگ`).
  - Persian colors separated by `| , ، ; ؛` or newline; counts like `آبی ۱` ignored.
  - Note: configured path has a space before `.xlsx`; `locate_file()` tolerates
    filename differences.
- `color_map`: `E:\Luxbaz\All Codes\Projects\01-New_Luxbaz_Product\Common Data\color_mapping.xlsx`
  - Column 1 Persian name, column 2 English name (e.g. آبی → Blue).

`process` stops before touching images if either file is missing. Unmapped
colors / unknown codes / missing `color_refs` are logged in `missing` sheet.

---

## 4. Key settings

`settings.json` (tracked, shared):
- paths: `source_dir` originals, `converted_dir` ai-upload, `ai_edited_dir`
  ai-edited, `output_dir` processed, `final_dir` site-ready,
  `color_report` data/reports/color-report.xlsx, `manifest`
  data/output/processed/manifest.json.
- `encoding`: `max_bytes` 102400 (100 KB), quality 88→30, WebP method 4,
  `convert_max_side` 1600, blur radii fallback.
- color rules/refs/modifiers/families, database and color-map column config.

`settings.local.json` (local only, must keep): absolute Excel paths.
`IMAGE_SETTINGS` env var can point to an alternate settings file.

---

## 5. Code structure (`image_processor/`)

| Module | Role |
|---|---|
| `cli.py` | `convert` / `process` / `finalize` dispatch, usage |
| `config.py` | settings load + local merge, immutable `Config`, path safety |
| `converter.py` | shared WebP engine; `convert` (originals → ai-upload), `finalize` (processed → site-ready); creates target folders even when empty |
| `processor.py` | `process` workflow: manifest resume, DB/color matching, naming, copy unchanged, report |
| `database.py` | Excel reader/locator, Persian→English color resolution |
| `color_detection.py` / `color_math.py` / `color_naming.py` | pixel analysis, Lab/HSV distance, clustering + assignment |
| `manifest.py` | atomic manifest load/save, keys relative to `ai_edited_dir` |
| `report.py` | writes `color-report.xlsx` |
| `text.py`, `logging_setup.py` | normalization helpers, UTF-8 console logging |

Design docs: `ARCHITECTURE.md`, `WORKFLOW.md`, `CHANGELOG.md`, `README.md`.

---

## 6. Decisions made so far

- Refactored monolithic script into modular `image_processor/` package while
  preserving algorithms/thresholds/naming/report/manifest formats.
- Renamed `photoroom` → `ai-edited` and `converted` → `ai-upload`;
  `process` copies AI-edited files unchanged into `processed`; `finalize`
  performs final site WebP compression.
- Deleted stale root `color.xlsx` (old ignored report copy) and caches
  (`.pytest_cache`, `__pycache__`). Do not delete `data/` or `settings.local.json`.
- `convert`/`finalize` now create target folders up front (fixes missing
  `site-ready` when `processed` is empty).
- Manifest keys stay relative to AI-edited root, so manifest remains valid after
  folder rename/move.

---

## 7. Important warning about data

- The user's image data under `data/` was present after migration (191
  `ai-edited`, 1 `ai-upload`) but later all `data/input` and `data/output`
  folders were found **empty** locally. `data/` is gitignored and never pushed
  to the remote; ask the user whether images were moved/deleted intentionally
  before doing anything.
- Older Git history (`428286e` and earlier) still contains some product images
  under `Product images/` and `processed/` (26 image files) that can be
  recovered with `git` if needed.
- Never delete or modify original/input images; preserve originals.

---

## 8. Git/agent rules

Follow `AGENTS.md`:
1. Check `git status`, current branch, `git log -1`.
2. Never develop directly on `main`/`master`; create `feature/...` or `bugfix/...` branch.
3. Commit logical changes, run `python -m pytest -q`, push, then merge to `main` and push `main`.
4. Do not delete branches or force-push without explicit confirmation.

---

## 9. How to start a new chat

Give the new chat this prompt:

> Read `HANDOFF.md` first, then `AGENTS.md` and `WORKFLOW.md`. Check git status/branch.
> Continue the Luxbaz Image Processing project from the state described there.
> Ask before deleting/moving any user images.

Include the repository path:
`E:\Luxbaz\All Codes\Projects\01-New_Luxbaz_Product\Image Processing`.
