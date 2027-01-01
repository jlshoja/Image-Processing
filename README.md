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


## Stage 2 (2027-01-01) — customer profiles: own paths, front+side

- A customer profile (`--profile <profile_id>`, anything but
  `luxbaz_handbag`) writes its own paths so stores never mix:
  `data/output/site-ready-<profile_id>/`,
  `data/reports/manifest-<profile_id>.json` and
  `data/reports/color-report-<profile_id>.xlsx`. Only the shipped
  default path values are suffixed; an explicitly configured custom
  path is respected. Luxbaz keeps `site-ready/` + `manifest.json`.
  The builder command therefore passes the manifest full path
  `..\product-image-processor\data\reports\manifest-<profile_id>.json`
  and the importer env `IMAGE_LOCAL_FOLDER` points at
  `site-ready-<profile_id>` (both filled by the suite scripts).
- Front + side photos of the same colour: Front becomes the one
  variation image and the rest become gallery in the manifest; no
  ambiguity hold. The builder applies the same rule to older
  manifests that still carry both as variation.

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
    "product_db": "E:\\path\\to\\Product Database.xlsx",
    "color_map": "E:\\path\\to\\color_mapping.xlsx"
  }
}
```

- Environment variable `IMAGE_SETTINGS` can point to a different settings file.
- Tracked defaults already point at the exact shared files
  (`paths.product_db = ../Common Data/Product Database.xlsx`,
  `paths.color_map = ../Common Data/color_mapping.xlsx`, relative to the
  project root) and at the actual database columns (fallback
  `database.code_column = 1`, `database.color_column = 14`; header names
  `کد محصول` / `رنگ` are matched first, the fallback is only used — with a
  warning — when a header is absent).
- Workbook lookup is exact by default (`paths.allow_fuzzy_match = false`).
  Setting it to `true` is an explicit opt-in: a fuzzy-resolved file is then
  used with a WARNING naming both the configured and resolved filenames.
- Filename label overrides live in `files.color_name_overrides`
  (`Café au Lait (Nescafé)` → `Nescafe`,
  `Dark Café au Lait (Nescafé)` → `Dark_Nescafe`); the same values are the
  built-in defaults when the key is absent.

## Running the application

### Interactive launcher

Run `run.bat` and choose:

1. Prepare photos for AI (originals → ai-upload, WebP < 100 KB)
2. Process AI-edited photos (ai-edited → site-ready) — then choose a profile:
   1. Default / legacy Luxbaz (no `--profile` flag; the CLI default is
      `luxbaz_handbag`)
   2. `luxbaz_handbag`
   3. `example_shoes`
   4. `example_accessories`
   5. Custom profile name (`profiles/<name>.json` must exist; letters,
      digits, `_` and `-` only)
   6. Back to the main menu
3. Exit

The profile menu only applies to `process` (stage 1 `convert` does not use a
profile). Before anything is written, `run.bat` shows the selected profile
and the exact command and asks for Y/N confirmation — the CLI has no dry-run
flag. Answering N, an invalid custom name, or a missing custom profile file
returns to the profile menu without processing anything. Extra arguments
given to `run.bat` are forwarded to the Python command, for example
`run.bat --reprocess`; do not pass `--profile` that way, choose it in the
menu instead.

### Command line

```bash
python -m image_processor convert
python -m image_processor process
python -m image_processor process --reprocess
python -m image_processor process --profile example_shoes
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
  `process --reprocess` reruns every discovered source: a recomputed output
  at the same path replaces the old file in place; if the recomputed name
  differs, the new file is written, the manifest entry is updated, and the
  old file is left in place and reported as `stale output: <path>` in the
  `missing` sheet (never silently deleted). A failure during reprocess
  keeps the previous valid manifest entry and output.
- **Image policy (default `image_policy.mode = "main-gallery-count-v1"`):**
  before writing anything for a product, the effective layout (existing
  `site-ready/<code>/` files + manifest records + this run's planned
  outputs, union by output path, each path counted once) must contain
  exactly one `Main` and zero or one `Gallery_01`. A missing `Gallery_01`
  never holds. On a violation (`MISSING_MAIN`, `MULTIPLE_MAIN`,
  `MULTIPLE_GALLERY_01`) nothing is written for that product, existing
  files/manifest entries are preserved, one `held: ...` row is added to the
  `missing` sheet, other products continue, and the exit code is `1`.
  `image_policy.mode = "legacy"` is the explicit opt-in rollback to the
  previous behavior (no count holds). An unknown mode fails before
  processing.
- Writes `data/reports/color-report.xlsx` (`detected` and `missing` sheets).

### Minimal model: no image vs declared-but-missing image

Minimal information in one simple Excel file is the basis. A product
with **no declared image** (no folder, an empty folder, or no
`ai-edited` folder at all) passes this stage **without error** and is
built without an image downstream; only an image the store's own policy
requires (a role `min`, or Luxbaz `Main`) is an error when undeclared,
and an absent optional image (e.g. `Gallery_01`, a `min: 0` role) never
holds. A **declared** image — a presented file, or a manifest entry —
that is missing, corrupt, or cannot be bound to its variation
combination is different: it gets a clear `held:` row in the `missing`
sheet (simple Persian for the operator: «نگه داشته شود … محصول قبل از
ایمپورت ساخته نشود؛ عکس را درست کنید و دوباره اجرا کنید»), the exit
code is `1`, other products continue, and healthy outputs already
written stay in place. Downstream must not import any product with a
`held:` row. Fixing the image and rerunning completes only what is
left: healthy outputs are skipped and never rewritten, a corrupt or
deleted output with its source present is regenerated, and a failure
during `--reprocess` keeps the previous healthy output and manifest
entry (warning row, no hold). A manifest-declared image whose source
and output are both gone stays declared, so the hold repeats on every
rerun until the source is restored. The manifest and the report are
written atomically (temporary file, then replace), never half-written;
a corrupt/truncated manifest stops the run before anything is
processed, with a simple Persian error, and is left untouched.
Missing optional input fields are not errors: a minimal Excel without
a color column/cell, a partial `database`/`color_map` config, a
single-sheet workbook with a different sheet name, absent
settings sections/path/encoding keys (defaults fill in), absent
profile optional fields, and legacy manifest entries without
role/binding fields all work.

### Profile-driven images (Stage C / C5)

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
  carry a label for each `binding_selector` attribute (here colour only,
  e.g. `black front.png` → `SH1_Black_Front.webp`, serving every size of
  that colour in Import Builder; Stage C C8 aligned this profile with
  the Builder selector); a missing label is reported and skipped, never
  guessed. A profile may still select a fuller combination such as
  colour+size.

Input labels for the generic policies are defined in the profile:
`attribute_values` maps an input label to its canonical value and filename
token, `view_labels` maps a label to a role/view, and a bare number is the
image index. Roles carry `min` / `max` / `per_binding_max` counts; a product
violating its own profile's role policy is held (nothing written for it,
exit code `1`), exactly like the Luxbaz count hold. A fresh profile never
inherits Luxbaz defaults: an unknown field, policy or template placeholder
is a configuration error before processing. The generic WebP conversion is
unchanged; a non-Luxbaz profile may override `images.encoding`.

**New store, exact method:** copy an example profile to
`profiles/<store>.json`, set `profile_id` to the file name, choose
`variation-image-v1` when each image belongs to a variation combination
or `generic-gallery-v1` for product/gallery images, list only that
store/category's attributes in `binding_selector` (e.g. mobile
`["model", "capacity"]`, bag `["color"]` — no other category's
attribute is needed or consulted), enumerate every input label in
`attribute_values` (`label -> {"value": canonical, "token": filename
token}`) and `view_labels`, set role `min` only for images that store
truly requires, and use a template such as
`{sku}_{model}_{capacity}[_{view}].webp` (`[...]` drops when empty).
Name each input file with its combination labels, e.g.
`iphone 15 256 front.png`, inside `data/input/ai-edited/<sku>/`, then
run `python -m image_processor process --profile <store>` (or menu
choice 5 in `run.bat`). A generic profile consults no product database
or color mapping, so the store's minimal Excel needs no color column
for this stage.

The manifest carries the role and binding additively — `profile_id`,
`image_policy`, `role` (`featured` / `gallery` / `variation`) and
`binding: {type: product|gallery|variation, sku, attributes}` (plus
`alt_text` / `title` when the profile defines templates). Existing fields
are unchanged, so current consumers keep working and ignore the new fields.

## Tests

```bash
python -m pytest -q   # 170 tests (153 Stage B/C/run.bat + 17 declared-image/minimal-model)
```

Current normalization/slug behavior is unchanged and is characterized by
the embedded contract vectors in `tests/color_vectors.json`
(`COL`/`SLUG`/`OVR`/`FAM`) and `tests/image_policy_vectors.json`
(`IMG-001`..`IMG-007`, default and legacy). See
`docs/REFACTORING_CHANGELOG.md` for the Stage B record and
`tests/test_stage_c_c5.py` for the profile-driven image policies.

## Documentation

- `docs/HANDOFF.md` – current project state and how to continue in a new chat
- `docs/ARCHITECTURE.md` – module structure and design decisions
- `docs/WORKFLOW.md` – complete input/output workflow and file rules
- `docs/REFACTORING_CHANGELOG.md` – refactoring record
- `CHANGELOG.md` – changes made over time
