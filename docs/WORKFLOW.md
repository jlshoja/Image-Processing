# Image Processing Workflow

## Overview

```
Original photos                  External AI                  AI-edited photos
data/input/originals/  ──►  [convert]  ──►  data/output/ai-upload/  ──►  AI edit tool
                                                                               │
                                                                               ▼
                                                                     data/input/ai-edited/<code>/
                                                                               │
                                                                               ▼
                                                            [process] (Persian labels + color
                                                             matching + WebP < 100 KB)
                                                                               │
                                                                               ▼
                                                                  data/output/site-ready/<code>/
```

`process` is a single merged stage (v3.0.0): it writes final, validated WebP
files directly to `site-ready/`. There is no separate `processed/` intermediate
folder or `finalize` command anymore.

## Directory structure

```
data/
  input/
    originals/                  # original product photos (never modified)
    ai-edited/                  # AI-edited photos grouped by product code folder
  output/
    ai-upload/                  # stage 1: WebP under 100 KB for AI upload
    site-ready/                 # stage 2: final standardized WebP under 100 KB
  reports/
    color-report.xlsx           # Excel color report (detected, missing)
    manifest.json               # resume / idempotency manifest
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
data/input/ai-edited/<product-code>/<filename with Persian labels>.<ext>
```

The folder name must match the product code in the product database. Images
placed directly in `ai-edited/` (not inside a product-code folder) are skipped
with a log message.

## Stage 2: process — labels, color matching and final WebP

**Input:** `data/input/ai-edited/<product-code>/` images.

**Outputs:**
- `data/output/site-ready/<product-code>/<ProductCode>_<Color>[_<View>][_NN].webp`
- `data/reports/manifest.json`
- `data/reports/color-report.xlsx`

Stages:

1. **Input validation** – product database and color mapping Excel files are
   located (tolerating small filename differences). If either is missing, the
   workflow stops before creating any output.
2. **Resume check** – load `manifest.json`; entries whose output files no
   longer exist are removed and regenerated. Already-manifested images are
   skipped; new images are pending.
3. **Filename label parsing** – each source filename stem is checked against:
   - **Persian color names** from `color_mapping.xlsx` (Persian → English
     columns). Matching treats spaces/ZWNJ/half-spaces as equivalent
     automatically; every other spelling difference is not normalized and is
     reported as `unrecognized Persian label` (the file is skipped). Longest
     color name wins. The mapping's `Color code` column is not used.
   - **Image view labels** (Persian/English digits equivalent, optional space
     before numbers):
     - `نمای جلو`, `جلو` → `Front`
     - `نمای بغل`, `بغل`, `نمای جانبی`, `جانبی` → `Side`
     - `نمای پشت`, `پشت` → `Back`
     - `نمای بالا`, `بالا` → `Top`
     - `نمای بالا ۱`, `بالا ۱`, `نمای بالا۱`, `بالا۱` → `Top_01`
     - `نمای بالا ۲`, `بالا ۲`, `نمای بالا۲`, `بالا۲` → `Top_02`
     - `شاخص ۱`, `شاخص 1` → `Main`
     - `شاخص ۲`, `شاخص 2` → `Gallery_01`
     - No label → no view identifier in the filename.
   - Any unlisted Persian label (or ambiguous multiple labels) is logged and
     added to the `missing` sheet; the file is skipped and the user is asked.
4. **Color identification** (priority):
   - **Persian color in filename** → lookup in `color_mapping.xlsx`; mapping's
     English name is used for the filename (with `Nescafe` for
     `Café au Lait (Nescafé)` and `Dark_Nescafe` for
     `Dark Café au Lait (Nescafé)`; spaces in other names become `_`).
   - **No Persian color in filename** → existing automatic method:
     - Single allowed color in product DB → used directly, no analysis.
     - Multi-color product → downscale (max side 400), object mask from alpha
       or background border median, dominant object color (mode of quantised
       RGB pixels), HSV rule-based detection, greedy image clustering and
       Hungarian assignment of clusters to distinct allowed colors (Lab/HSV
       distance, dummy penalty). Unknown product / empty list → detected color.
   - Color names are canonicalized internally via `settings.json`
     `color_families`, but filename output uses the mapping English token.
5. **Naming and conversion**
   - Standard stem: `ProductCode_Color_View` (with view) or `ProductCode_Color`
     (without view); repeated label combinations get `_02`, `_03`, …
   - Each image is converted to a real WebP under 100 KB using the shared
     compression engine (max side 1600 px, quality 88→30, blur fallback).
   - Written to `<name>.part.webp`, validated (format check + full decode), then
     atomically renamed to `<name>.webp`.
   - Source AI-edited files are never modified.
   - Manifest saved atomically after every image.
6. **Report** – `color-report.xlsx` rewritten with `detected` and `missing`
   sheets; if open in Excel, run finishes with a warning.

## File management rules

- Original/input images are never deleted or overwritten.
- Outputs are written only under configured output/report directories; outputs
  inside inputs are refused.
- Duplicate filenames are resolved deterministically (`_02`, `_03`, ... for
  standard names; suffix for conversion collisions).
- Manifest and conversion temp files use atomic replacement.
- Re-running `process` is idempotent; deleting an output regenerates it.

## Directory migration history

From the old pre-refactoring layout (verified with counts and SHA-256 hashes):

| Old location | Current location |
| --- | --- |
| `Product images raw/` | `data/input/originals/` |
| `Product images photoroom/` (later `data/input/photoroom/`) | `data/input/ai-edited/` |
| `converted/` (later `data/output/converted/`) | `data/output/ai-upload/` |
| `final image renamed/` (later `data/output/processed/`) | `data/output/site-ready/` |
| `color.xlsx` | `data/reports/color-report.xlsx` |

`data/output/processed/` is obsolete since v3.0.0 (merged into `site-ready/`).
Manifest entries store paths relative to the AI-edited root, so manifest stays
valid after moving folders.

## Profile-driven images (Stage C / C5)

The image role, filename template, input labels and named image policy come
from the selected profile (`profiles/<profile_id>.json`, `profile-bundle.v1`,
only `catalog.images` is consumed here). Select it with
`python -m image_processor process --profile <profile_id>` or
`image_profile.profile_id` in settings; the default is `luxbaz_handbag`,
whose behaviour above is unchanged (`main-gallery-count-v1`, or `legacy` as
the explicit rollback in `image_policy.mode`).

Named policies:

- `main-gallery-count-v1` / `legacy` — the current Luxbaz workflow above.
- `generic-gallery-v1` (`profiles/example_accessories.json`) — product /
  gallery images named by the profile template, e.g.
  `{sku}_{model}_{view}_{index}.webp`; no color name is required and the
  Luxbaz `Main` rule does not apply. An optional `binding_selector`
  (here `model`) binds an image to that variation combination; without
  attribute labels it binds to the product gallery.
- `variation-image-v1` (`profiles/example_shoes.json`) — every image must
  carry a label for each `binding_selector` attribute (here color + size,
  e.g. `black 42 front.png` → `SH1_Black_42_Front.webp`); a missing label is
  reported and skipped, never guessed.

Input labels for the generic policies are defined in the profile:
`attribute_values` maps an input label to its canonical value and filename
token, `view_labels` maps a label to a role/view, and a bare number is the
image index. Roles carry `min` / `max` / `per_binding_max` counts; a product
violating its own profile's role policy is held (nothing written for it,
exit code `1`), exactly like the Luxbaz count hold. A fresh profile never
inherits Luxbaz defaults: an unknown field, policy or template placeholder
is a configuration error before processing. The generic WebP conversion is
unchanged; a non-Luxbaz profile may override `images.encoding`.

The manifest carries the role and binding additively — `profile_id`,
`image_policy`, `role` (`featured` / `gallery` / `variation`) and
`binding: {type: product|gallery|variation, sku, attributes}` (plus
`alt_text` / `title` when the profile defines templates). Existing fields
are unchanged, so current consumers keep working and ignore the new fields.
