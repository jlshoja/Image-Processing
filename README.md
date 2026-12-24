# Image Processing (Luxbaz)

A Python desktop/CLI tool for processing Luxbaz product photos.

It provides two workflows:

1. **Convert** – turns original photos into WebP files under a 100 KB size limit,
   keeping the original file/folder names.
2. **Process** – reads Photoroom product photos grouped in product-code folders,
   looks up each product's allowed colors in an Excel product database, detects
   the color of every photo, and copies it (unchanged) to the processed folder
   with names such as `FA-1959-navy-01.webp` or `FA-1959-cream-main.webp`.

## Requirements

- Python 3.10 or newer
- Dependencies in `requirements.txt`: `numpy`, `openpyxl`, `Pillow>=9.1`, `pillow-heif`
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
    originals/      # original photos to convert (never modified)
    photoroom/      # product photos grouped by product code folder
  output/
    converted/      # WebP results of the convert workflow
    processed/      # color-named results of the process workflow + manifest.json
  reports/
    color-report.xlsx   # Excel report produced by the process workflow
```

All directories are configurable in `settings.json` and are created
automatically when needed. Output folders are always separate from input
folders; the application refuses to write outputs inside an input folder.

## Configuration

- `settings.json` (tracked in Git): shared settings – paths, encoding/compression
  settings, product database column mapping, color rules/references/modifiers,
  color matching weights, naming rules.
- `settings.local.json` (local only, gitignored): machine-specific paths,
  especially `product_db` and `color_map` pointing to the Excel files in
  `Common Data`. It is deep-merged on top of `settings.json`.
  See `settings.local.json.example` or create it as:

```json
{
  "paths": {
    "product_db": "E:\\path\\to\\Product Database .xlsx",
    "color_map": "E:\\path\\to\\color_mapping.xlsx"
  }
}
```

- Environment variable `IMAGE_SETTINGS` can point to a different settings JSON.

## Running the application

### Interactive launcher

Double-click or run `run.bat`, then choose:

1. Convert original photos to WebP under 100 KB
2. Name Photoroom photos by product color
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
python process_images.py             # show usage
```

### What the workflows do

**convert**

- Scans `data/input/originals/` recursively for supported images
  (`.jpg .jpeg .png .webp .bmp .tif .tiff .heic .heif`).
- Creates WebP files with the same relative paths/names in
  `data/output/converted/`.
- Uses quality search from 88 down to 30 (plus Gaussian blur fallback radii)
  to stay under the configured `max_bytes` limit (100 KB), and caps the longest
  side at `convert_max_side` (1600 px).
- Already-converted `.webp` files under the limit are copied unchanged.
- Duplicate stems from different extensions (e.g. `a.jpg` + `a.png`) are saved
  as `a.webp` and `a_png.webp` instead of overwriting.

**process**

- Reads photos from `data/input/photoroom/<product-code>/`.
- Matches folder code with the product code column in the product database
  and resolves allowed color names through `color_mapping.xlsx`.
- Single-color products: uses that color directly (no detection needed).
- Multi-color products: detects each photo's object color, clusters similar
  photos (same bag), and assigns distinct product colors via minimum-cost
  matching. Anything uncertain is flagged in the log and in the Excel report.
- Copies each image unchanged to `data/output/processed/<product-code>/` with
  names `<code>-<color>-01.webp` (or `<code>-<color>-main.webp` for featured
  photos whose filename contains `main`, `featured`, `hero` or `primary`).
- Saves progress to `manifest.json` after every image, so reruns skip already
  processed files and regenerate outputs deleted by hand.
- Writes `data/reports/color-report.xlsx` with `detected` and `missing` sheets.

Original images are never modified or deleted.

## Tests

```bash
python -m pytest
```

## Documentation

- `ARCHITECTURE.md` – module structure and design decisions
- `WORKFLOW.md` – complete input/output workflow and file rules
- `CHANGELOG.md` – changes made in the refactoring
