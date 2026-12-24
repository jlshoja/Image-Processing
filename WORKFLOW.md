# Image Processing Workflow

## Directory structure

```
data/
  input/
    originals/                  # original images (source for convert; never modified)
    photoroom/                  # Photoroom images grouped as photoroom/<product-code>/
  output/
    converted/                  # WebP outputs of convert (same relative paths/names)
    processed/                  # color-named images: processed/<product-code>/<name>.webp
       manifest.json            # processing manifest (resume / idempotency)
  reports/
    color-report.xlsx           # Excel color report (sheets: detected, missing)
```

Directories are resolved from `settings.json` → `paths` (with optional
overrides in `settings.local.json`). Missing output directories are created
automatically. The application will not write into an input directory.

## Workflow 1: convert (WebP under size limit)

**Input:** `data/input/originals/**` for supported extensions
(`.jpg .jpeg .png .webp .bmp .tif .tiff .heic .heif`).

**Output:** `data/output/converted/<same relative path>.webp`.

Stages per source file:

1. Existing destination is skipped (resume-safe).
2. `.webp` sources already ≤ 100 KB (`encoding.max_bytes`) are copied as-is.
3. Other images:
   - EXIF orientation applied; transparency composited onto white; converted to RGB.
   - Longest side capped at `encoding.convert_max_side` (1600 px) with Lanczos.
   - WebP encoded starting at `encoding.quality_start` (88). If too large, binary
     search quality between 30 and 87 to fit `max_bytes`.
   - If still too large, retry after Gaussian blur at `blur_radii`
     (0.8, 1.1, 1.4, 1.7). A warning is logged if even quality 30 does not fit.
4. Temporary file `<name>.part.webp` is written then atomically renamed, so an
   interrupted run never leaves a corrupt `.webp`.
5. Same-stem collisions within a folder (e.g. `a.jpg` + `a.png`) produce
   `a.webp` and `a_png.webp` instead of overwriting.

Originals are read-only and never modified.

## Workflow 2: process (color-based renaming)

**Input:** `data/input/photoroom/<product-code>/` images.

**Outputs:**
- `data/output/processed/<product-code>/<file>` (copied unchanged, same extension)
- `data/output/processed/manifest.json`
- `data/reports/color-report.xlsx`

Stages:

1. **Input validation** – product database and color mapping Excel files are
   located (tolerating small filename differences). If either is missing, the
   workflow stops before creating any output.
2. **Resume check** – load `manifest.json`; remove entries whose output files no
   longer exist (they are regenerated). Images already in the manifest are
   skipped; new images are pending.
3. **Database lookup** – for each folder name, normalize the code (`norm_code`)
   and read allowed colors from the product database. Color text is split on
   `| , ، ; ؛ newline`, trailing counts (`آبی ۱`) are removed, and each Persian
   name is mapped to English via `color_mapping.xlsx`, then canonicalized
   (synonyms + modifiers, e.g. `navy-blue` → `navy`).
4. **Color detection / assignment**
   - Single allowed color: that color is used for every image with no image
     analysis.
   - Multi-color product: each image is downscaled (max side 400), its object
     mask is computed from alpha or background border median, and its dominant
     object color is measured. Photos are greedily clustered by color identity
     distance; clusters are matched to distinct allowed colors with a
     minimum-cost (Hungarian) assignment using Lab/HSV distance and a dummy
     penalty so poorly fitting colors are not forced. Detected/used colors,
     hex values, distances and uncertain matches are logged.
   - Products without a database row or without allowed colors fall back to
     the detected color.
5. **Naming and copying**
   - Featured photos (filename token contains `main`, `featured`, `hero`,
     `primary`) → `<product-code>-<color>-main<.ext>`, then `-1`, `-2`...
   - Other photos → `<product-code>-<color>-01<.ext>`, `-02`, ... next free
     sequence number.
   - Existing stems and files on disk are checked to avoid collisions.
   - The original file is copied byte-for-byte with `shutil.copy2` (no format
     conversion or recompression).
   - The manifest is saved atomically after every image.
6. **Report** – `color-report.xlsx` is rewritten with a `detected` sheet (one
   row per manifest output) and a `missing` sheet (unmapped colors, missing
   color references, missing database codes/empty color lists, unreadable
   images). If the report is open in Excel, the run continues with a warning.

## File management rules

- Original/input images are never deleted or overwritten.
- Outputs are written only under configured output/report directories.
- Duplicate filenames are resolved deterministically (suffix for convert,
  incrementing sequence for process).
- Manifest writes use a `.tmp` file + atomic replace.
- Running `process` repeatedly is idempotent; deleting an output regenerates it
  on the next run.
- Unreadable/corrupt images are logged and recorded in the `missing` sheet
  without stopping the batch.

## Recovery from old directory layout

During the refactoring, existing data was migrated with verified file counts
and SHA-256 hashes:

| Old location | New location |
| --- | --- |
| `Product images raw/` | `data/input/originals/` |
| `Product images photoroom/` | `data/input/photoroom/` |
| `converted/` | `data/output/converted/` |
| `final image renamed/` | `data/output/processed/` |
| `color.xlsx` | `data/reports/color-report.xlsx` |

Manifest entries store paths relative to the processed/photoroom roots, so the
existing manifest remained valid after the move.
