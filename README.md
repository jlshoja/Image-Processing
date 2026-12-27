# Image Processing (Luxbaz)

A Python tool for the Luxbaz product-image workflow.

It automates two stages around an external AI editing step:

1. **convert** – compresses original product photos to WebP under 100 KB so
   they are easy to upload to an AI image editor.
2. **process** – reads AI-edited photos from `data/input/ai-edited/<product-code>/`,
   recognizes Persian filename labels (color + image view), matches each
   product's allowed colors from the Excel product database and color mapping,
   falls back to automatic color detection when no Persian color is in the
   filename, and writes the final WebP files under 100 KB directly to
   `data/output/site-ready/<product-code>/`.

The old separate `finalize` stage and `data/output/processed/` intermediate
folder were removed (v3.0.0): `process` now names and converts in one pass.

## Requirements

- Python 3.10 or newer
- `requirements.txt`: `numpy`, `openpyxl`, `Pillow>=9.1`, `pillow-heif`
- For tests: `requirements-dev.txt` (adds `pytest`)

## Installation

```bash
pip install -r requirements.txt
# for running tests
pip install -r requirements-dev.txt
```

## Directory structure

```
data/
  input/
    originals/      # original product photos (never modified)
    ai-edited/      # AI-edited product photos grouped by product code folder
  output/
    ai-upload/      # stage 1: WebP under 100 KB for uploading to the AI tool
    site-ready/     # stage 2: final standardized WebP under 100 KB
  reports/
    color-report.xlsx
    manifest.json
```

All directories are configurable in `settings.json` and are created
automatically when needed. Outputs are always written outside input folders;
the application refuses to write outputs inside an input folder.

## Configuration

- `settings.json` (tracked in Git): shared settings – paths, WebP encoding
  limits, product database column mapping, color rules/references/modifiers,
  color matching weights, naming rules.
- `settings.local.json` (local only, gitignored): machine-specific paths,
  especially `product_db` and `color_map` pointing to the Excel files in
  `Common Data`. It is deep-merged on top of `settings.json`.
  Use `settings.local.json.example` as a template:

```json
{
  "paths": {
    "product_db": "E:\\path\\to\\Product Database .xlsx",
    "color_map": "E:\\path\\to\\color_mapping.xlsx"
  }
}
```

- Environment variable `IMAGE_SETTINGS` can point to a different settings file.

## Running the application

### Interactive launcher

Run `run.bat` and choose:

1. Prepare photos for AI (originals → ai-upload, WebP < 100 KB)
2. Process AI-edited photos (ai-edited → site-ready, Persian labels + color +
   final WebP)
3. Exit

### Command line

```bash
python -m image_processor convert
python -m image_processor process
```

The backward-compatible entry point also works:

```bash
python process_images.py convert
python process_images.py process
python process_images.py              # show usage and folders
```

## Workflow in detail

### Stage 1 — convert (prepare for AI)

- Scans `data/input/originals/` recursively for supported images.
- Writes WebP files under 100 KB to `data/output/ai-upload/`, keeping names
  and folder structure.
- Quality search from 88 down to 30 plus blurred fallback to fit `max_bytes`;
  longest side capped at 1600 px.
- `.webp` files already under the limit are copied unchanged.
- Extension collisions (`a.jpg` + `a.png`) become `a.webp` and `a_png.webp`.

### External AI step

Upload the files from `data/output/ai-upload/` to your AI editing tool. Save the
edited results into `data/input/ai-edited/<product-code>/` (the folder name
must match the product code in the product database).

### Stage 2 — process (label recognition, color matching, final WebP)

- Reads images from `data/input/ai-edited/<product-code>/`.
- **Persian filename labels** are parsed (spacing / ZWNJ variations are
  accepted automatically):
  - Color: longest exact Persian color name from `color_mapping.xlsx`
    (except spacing); the English display name is used in the filename.
    Special filename names: `Café au Lait (Nescafé)` → `Nescafe`,
    `Dark Café au Lait (Nescafé)` → `Dark_Nescafe`. The mapping's
    `Color code` column is not used in filenames. Unlisted Persian spellings
    are reported and the file is skipped (it is never silently corrected).
  - View: `جلو`/`نمای جلو` → `Front`; `بغل`/`نمای بغل`/`جانبی`/`نمای جانبی` →
    `Side`; `پشت`/`نمای پشت` → `Back`; `بالا`/`نمای بالا` → `Top`;
    `بالا ۱`/`نمای بالا ۱` (and English digit) → `Top_01`; `بالا ۲`/`نمای بالا ۲`
    → `Top_02`; `شاخص ۱` → `Main`; `شاخص ۲` → `Gallery_01`.
    If no view label exists, no view identifier is added.
- **Color priority:** Persian color in filename → mapping English name; else
  the existing automatic color detection / clustering / assignment method
  against the product database's allowed colors.
- **Naming:** `ProductCode_Color_ImageType.webp` or `ProductCode_Color.webp`;
  repeated labels get `_02`, `_03`, … suffixes.
- **Output:** actual WebP files under 100 KB (same compression engine as
  `convert`, max side 1600 px, quality 88→30 + blur fallback), validated after
  writing, saved directly to `data/output/site-ready/<product-code>/`.
- Saves progress per image in `data/reports/manifest.json`; reruns skip
  already processed images and regenerate deleted outputs.
- Writes `data/reports/color-report.xlsx` (`detected` and `missing` sheets).

## Tests

```bash
python -m pytest
```

## Documentation

- `HANDOFF.md` – current project state and how to continue in a new chat
- `ARCHITECTURE.md` – module structure and design decisions
- `WORKFLOW.md` – complete input/output workflow and file rules
- `CHANGELOG.md` – changes made over time
