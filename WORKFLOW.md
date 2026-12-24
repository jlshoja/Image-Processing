# Image Processing Workflow

## Overview

```
Original photos                  External AI                    AI-edited photos
data/input/originals/  ──►  [convert]  ──►  data/output/ai-upload/  ──►  AI edit tool
                                                                               │
                                                                               ▼
                                                                     data/input/ai-edited/<code>/
                                                                               │
                                                                               ▼
                                                                    [process] (color + rename)
                                                                               │
                                                                               ▼
                                                                   data/output/processed/<code>/
                                                                               │
                                                                               ▼
                                                                    [finalize] (WebP < 100 KB)
                                                                               │
                                                                               ▼
                                                                   data/output/site-ready/<code>/
```

## Directory structure

```
data/
  input/
    originals/                  # original product photos (never modified)
    ai-edited/                  # AI-edited photos grouped by product code folder
  output/
    ai-upload/                  # stage 1: WebP under 100 KB for AI upload
    processed/                  # stage 2: renamed + color-matched images
      manifest.json             # resume / idempotency manifest
    site-ready/                 # stage 3: WebP under 100 KB for website upload
  reports/
    color-report.xlsx           # Excel color report (detected, missing)
```

Directories are resolved from `settings.json` → `paths` (with optional
overrides in `settings.local.json`) and created automatically when needed. The
application refuses to write outputs inside input folders.

## Stage 1: convert — prepare photos for AI

**Input:** `data/input/originals/**` for supported extensions
(`.jpg .jpeg .png .webp .bmp .tif .tiff .heic .heif`).

**Output:** `data/output/ai-upload/<same relative path>.webp`.

1. Existing destination is skipped (resume-safe).
2. `.webp` sources already ≤ 100 KB (`encoding.max_bytes`) are copied as-is.
3. Other images:
   - EXIF orientation applied; transparency composited onto white; RGB.
   - Longest side capped at `encoding.convert_max_side` (1600 px), Lanczos.
   - WebP quality search from `quality_start` (88) down to `quality_floor` (30)
     to fit `max_bytes` (102400 bytes = 100 KB).
   - Gaussian blur fallback radii (0.8, 1.1, 1.4, 1.7) if quality 30 is still
     too large; a warning is logged if it cannot fit.
4. Written via temporary `<name>.part.webp` + atomic rename.
5. Same-stem collisions (`a.jpg` + `a.png`) become `a.webp` + `a_png.webp`.

Originals are read-only and never modified.

## External AI step

Upload the compressed files from `data/output/ai-upload/` to your AI editing
tool. Put the edited results in:

```
data/input/ai-edited/<product-code>/<any-name>.<ext>
```

The folder name must match the product code in the product database. Images
placed directly in `ai-edited/` (not inside a product-code folder) are skipped
with a log message.

## Stage 2: process — color match and rename AI-edited images

**Input:** `data/input/ai-edited/<product-code>/` images.

**Outputs:**
- `data/output/processed/<product-code>/<name>.<ext>` (copied unchanged)
- `data/output/processed/manifest.json`
- `data/reports/color-report.xlsx`

Stages:

1. **Input validation** – product database and color mapping Excel files are
   located (tolerating small filename differences). If either is missing, the
   workflow stops before creating any output.
2. **Resume check** – load `manifest.json`; entries whose output files no
   longer exist are removed and regenerated. Already-manifested images are
   skipped; new images are pending.
3. **Database lookup** – normalize folder code and read allowed colors from the
   product database. Color text is split on `| , ، ; ؛ newline`, trailing counts
   (`آبی ۱`) are removed, Persian names map to English via `color_mapping.xlsx`,
   then canonicalized (synonyms + modifiers, e.g. `navy-blue` → `navy`).
4. **Color detection / assignment**
   - Single allowed color: used directly, no image analysis.
   - Multi-color product: downscale image (max side 400), compute object mask
     from alpha or background border median, measure dominant object color,
     greedily cluster similar photos, match clusters to distinct allowed colors
     with minimum-cost Hungarian assignment using Lab/HSV distance and a dummy
     penalty. Logs show detected/used color, hex, distance and uncertain
     matches.
   - Products without a database row or allowed colors fall back to detected
     color.
5. **Naming and copying**
   - Featured photos (filename token contains `main`, `featured`, `hero`,
     `primary`) → `<code>-<color>-main<.ext>` then `-1`, `-2`, ...
   - Other photos → `<code>-<color>-01<.ext>`, `-02`, ... next free sequence.
   - Existing stems and files on disk are checked to avoid collisions.
   - Source file copied byte-for-byte with `shutil.copy2` (no recompression).
   - Manifest saved atomically after every image.
6. **Report** – `color-report.xlsx` rewritten with `detected` and `missing`
   sheets; if open in Excel, run finishes with a warning.

## Stage 3: finalize — prepare website images

**Input:** all images in `data/output/processed/**` (the manifest and other
non-image files are ignored).

**Output:** `data/output/site-ready/<product-code>/<same stem>.webp`.

- Uses the same WebP compression engine as `convert` (under 100 KB, max side
  1600 px, quality 88→30, blur fallback).
- Output is always `.webp`; product-code folders and color-based file names are
  preserved.
- Processed intermediate images and originals are not modified.
- Existing site-ready files are skipped (resume-safe).

## File management rules

- Original/input images are never deleted or overwritten.
- Outputs are written only under configured output/report directories; outputs
  inside inputs are refused.
- Duplicate filenames are resolved deterministically (suffix for conversion,
  incrementing sequence for process).
- Manifest and conversion temp files use atomic replacement.
- Re-running `process` is idempotent; deleting an output regenerates it.

## Directory migration history

From the old pre-refactoring layout (verified with counts and SHA-256 hashes):

| Old location | Current location |
| --- | --- |
| `Product images raw/` | `data/input/originals/` |
| `Product images photoroom/` (later `data/input/photoroom/`) | `data/input/ai-edited/` |
| `converted/` (later `data/output/converted/`) | `data/output/ai-upload/` |
| `final image renamed/` | `data/output/processed/` |
| `color.xlsx` | `data/reports/color-report.xlsx` |

Manifest entries store paths relative to the AI-edited root, so the existing
manifest stayed valid after moving the folder.
