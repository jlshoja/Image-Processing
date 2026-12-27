# Image Processing (Luxbaz)

A Python tool for the Luxbaz product-image workflow.

It automates three stages around an external AI editing step:

1. **convert** – compresses original product photos to WebP under 100 KB so
   they are easy to upload to an AI image editor.
2. **process** – reads AI-edited photos from `data/input/ai-edited/<product-code>/`,
   matches each product's allowed colors from the Excel product database and
   color mapping, detects/assigns colors, and copies the images with names such
   as `FA-1959-navy-01.webp` or `FA-1959-cream-main.webp` into
   `data/output/processed/<product-code>/`.
3. **finalize** – converts the processed images to WebP under 100 KB in
   `data/output/site-ready/<product-code>/` ready for upload to the website.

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
    processed/      # stage 2: color-matched and renamed images + manifest.json
    site-ready/     # stage 3: WebP under 100 KB final website images
  reports/
    color-report.xlsx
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
2. Process AI-edited photos (ai-edited → processed, rename + product color)
3. Prepare final website photos (processed → site-ready, WebP < 100 KB)
4. Exit

### Command line

```bash
python -m image_processor convert
python -m image_processor process
python -m image_processor finalize
```

The backward-compatible entry point also works:

```bash
python process_images.py convert
python process_images.py process
python process_images.py finalize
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

### Stage 2 — process (name and color-match AI-edited images)

- Reads images from `data/input/ai-edited/<product-code>/`.
- Looks up allowed colors from the product database + `color_mapping.xlsx`.
- Single-color products use that color directly; multi-color products have
  their colors detected, photos clustered, and distinct colors assigned.
- Copies each image unchanged to `data/output/processed/<product-code>/` with
  names `<code>-<color>-01.ext` or `<code>-<color>-main.ext` for featured
  images (`main`, `featured`, `hero`, `primary` in the source filename).
- Saves progress per image in `manifest.json`; reruns skip already processed
  images and regenerate deleted outputs.
- Writes `data/reports/color-report.xlsx` (`detected` and `missing` sheets).

### Stage 3 — finalize (prepare for website)

- Reads all processed images from `data/output/processed/`.
- Converts them to WebP under 100 KB in `data/output/site-ready/`, keeping
  product-code folders and color-based file names.
- Processed intermediate files and original images are never modified.

## Tests

```bash
python -m pytest
```

## Documentation

- `HANDOFF.md` – current project state and how to continue in a new chat
- `ARCHITECTURE.md` – module structure and design decisions
- `WORKFLOW.md` – complete input/output workflow and file rules
- `CHANGELOG.md` – changes made in the refactoring
