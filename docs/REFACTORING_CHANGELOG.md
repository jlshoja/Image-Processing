# REFACTORING_CHANGELOG — Stage B (`Image Processing`)

Contract: `ECOSYSTEM_CONTRACT 1.1.1` (owner-approved 2026-12-31).
Fixtures: `color-vectors.v1`, `image-policy-vectors.v1` (embedded copies in
`tests/color_vectors.json`, `tests/image_policy_vectors.json`).

## Baseline and environment (read this first)

- Baseline: branch `main`, HEAD `d5f023a`, clean tree, no tags (Stage A
  verified facts). D-004 backup (taken before any edit, full project copy
  including `settings.json`, `settings.local.json` and `data/`; the hidden
  `.git` folder was probably not copied):
  `E:\Luxbaz\All Codes\Projects\01-New_Luxbaz_Product\StageB_Backups\Image Processing\20261231-1445`
- **Git was NOT run by the refactoring agent** (no shell access to the PC):
  no branch, tag or commit was created. The owner must run the git steps at
  the end of this file. Nothing was pushed or merged.
- **Tests were run on the agent VM, not on this PC** (Python 3.12 venv with
  `pytest`, `numpy`, `openpyxl`, `Pillow`, `pillow-heif`). The owner must
  re-run `python -m pytest -q` on this PC before committing.
- Baseline test count on the VM before edits: **87 passed** (the
  `HANDOFF.md` claim of 87 was correct; the Stage A static count of 46
  `test_*` functions differs because of parametrization).
- Final test count on the VM: **133 passed** (87 baseline + 46 new).
- Real `data/` artifacts were not touched; all tests use temp directories.
  The leftover empty-looking `data/output/processed/` was left as-is
  (report only, no deletion).
- `Color_Import` and every other project were not opened or changed;
  `Common Data` was not modified (only the existence of
  `Common Data\Product Database.xlsx` and `Common Data\color_mapping.xlsx`
  was verified).

## I1 — Exact input paths, fallback columns, fuzzy opt-in

Mandatory order followed: D-004 backup → exact-path correction →
exact-resolution verification → fuzzy default off.

1. `settings.local.json` (gitignored, content not read by the agent): the
   single wrong string `Product Database .xlsx` was replaced with
   `Product Database.xlsx` (exactly 1 replacement). A probe for the
   analogous `color_mapping .xlsx` typo found no such string, so the
   `color_map` filename is not misspelled that way; its full path and any
   `database` column overrides inside `settings.local.json` were **not**
   verified (the file was not read) — the owner should eyeball it once.
2. `settings.json`: `paths.product_db = ../Common Data/Product Database.xlsx`,
   `paths.color_map = ../Common Data/color_mapping.xlsx`,
   `database.code_column = 1`, `database.color_column = 14` (was 2/15).
   `settings.local.json.example` typo fixed the same way.
3. Exact resolution verified: both exact filenames exist in `Common Data`
   (existence check only), and the relative `../Common Data/...` paths
   resolve to real files in a temp fixture mirroring the layout.
4. Only then: `paths.allow_fuzzy_match = false` added to `settings.json`;
   `database.locate_file(path, allow_fuzzy_match=False)` is exact-only by
   default. Explicit opt-in `true` fuzzy-matches and logs a **WARNING**
   naming both configured and resolved filenames. Ambiguous candidates
   still fail and are listed. Header-first column matching is unchanged;
   a missing header now warns and uses the 1-based fallback column.

## I2 — `process --reprocess` (additive)

- Default `process` skip behavior unchanged. `--reprocess` treats every
  discovered source as pending; a recomputed output at the same path
  replaces the file atomically in place (no `_02` from its own prior
  output); a different recomputed name writes the new file, updates the
  manifest entry, leaves the old file in place and adds a
  `stale output: <old relative path>` row to the report `missing` sheet
  plus a warning log. Collisions with a *different* source still suffix.
  Parse/convert failure keeps the previous valid manifest entry/output.
- `image_processor.processor.select_pending(...)` extracted for testing;
  `process(sources, config, *, reprocess=False) -> int` stays
  call-compatible.

## I3 — Config-driven filename overrides + characterization vectors

- `files.color_name_overrides` added to `settings.json` with the identical
  two entries (`Café au Lait (Nescafé)` → `Nescafe`,
  `Dark Café au Lait (Nescafé)` → `Dark_Nescafe`). They remain the built-in
  defaults in `naming.COLOR_NAME_OVERRIDES` when the key is absent; config
  entries merge over the defaults; lookup tolerates spaced/underscored
  label spellings. `color_filename_token(english, overrides=None)`.
- Nescafe family synonym unchanged: `nescafe → coffee` (D-002).
- `norm_text`/`slug` behavior unchanged. Embedded vectors copied verbatim
  into `tests/` and asserted for this project: `COL-001..008`,
  `SLUG-001..004`, `OVR-001..002`, `FAM-001` — **all pass, no mismatches**.

## I4 — Default `main-gallery-count-v1` count policy (D-006/D-007)

- `image_policy.mode` added to `settings.json`
  (`"main-gallery-count-v1"`); it is also the default when the section/key
  is absent. `"legacy"` is the explicit opt-in rollback (logged). Unknown
  values fail with `SystemExit` before any processing or writes.
- New pure helper module `image_processor/image_policy.py`:
  effective layout = union by canonical site-ready relative output path of
  existing `site-ready/<SKU>/` image files + existing manifest records for
  the SKU + planned outputs of pending sources (a pending source's prior
  manifest path is replaced by its planned path; a path present on disk
  and in the manifest, or reprocessed, counts once). Counts `Main` /
  `Gallery_01` including `_NN` suffix forms, across all colors.
- Hold semantics: preflight per SKU before converting/writing anything for
  that product. On `MISSING_MAIN` / `MULTIPLE_MAIN` /
  `MULTIPLE_GALLERY_01`: no image written, no manifest entry
  added/modified/removed for that product (stale entries included),
  existing files preserved, exactly one held row in `missing`:
  `held: <REASON> (<N> Main / <M> Gallery_01); fix: <remediation>; existing files are not changed`.
  Other products continue; report still written; exit code `1` if any
  product was held, else `0`. Missing `Gallery_01` never holds. Nothing
  is auto-selected, deleted, renamed or moved. No full
  `strict-color-product-v1` extras were added (Q-02 stays open).
- Embedded vectors `IMG-001..IMG-007` asserted in **both** default and
  legacy modes (exit code, new files, manifest delta, preserved entries/
  files, exact held rows) — **all pass, no mismatches**.

## I5 — Helper extraction

- `image_policy.py` (layout/count/verdict), `processor.select_pending`,
  per-item planning before conversion, `Config.with_sections`,
  `Config.allow_fuzzy_match` / `image_policy_mode` / `color_name_overrides`.
  Existing public APIs, manifest/report fields, atomic writes and
  per-image manifest saves are preserved.

## I6 — Docs

- `README.md`, `ARCHITECTURE.md`, `HANDOFF.md` updated (exact paths, fuzzy
  opt-in, columns 1/14, `--reprocess`, image policy + legacy rollback,
  actual test count 133). `HANDOFF.md` previously said color column 15;
  corrected to 14.

## Existing tests changed (none deleted or weakened)

- `tests/test_database.py::test_locate_file_tolerates_small_name_differences`
  → renamed `..._only_when_opted_in`: fuzzy behavior now requires
  `allow_fuzzy_match=True`; default exact-only failure asserted too (I1).
- `tests/test_workflow.py` workspace fixture now sets
  `image_policy.mode = "legacy"` explicitly: those tests encode the old
  default behavior (products without a `Main`, duplicate-`Main` `_02`
  suffixing, Nescafe overrides without a `Main`, ...). Their assertions are
  unchanged and now serve as the legacy-rollback coverage; the new default
  is covered by `tests/test_stage_b.py`.

## Files changed / new

Changed: `settings.json`, `settings.local.json.example`,
`settings.local.json` (local only, gitignored, 1 string),
`image_processor/config.py`, `image_processor/database.py`,
`image_processor/naming.py`, `image_processor/processor.py`,
`image_processor/cli.py`, `tests/test_database.py`,
`tests/test_workflow.py`, `README.md`, `ARCHITECTURE.md`, `HANDOFF.md`.
New: `image_processor/image_policy.py`, `tests/test_stage_b.py`,
`tests/color_vectors.json`, `tests/image_policy_vectors.json`,
`REFACTORING_CHANGELOG.md`.

## Owner steps on this PC (git + tests were not run by the agent)

```powershell
cd "E:\Luxbaz\All Codes\Projects\01-New_Luxbaz_Product\Image Processing"
python -m pytest -q
git status --short
git tag baseline/pre-refactor-2026-12-31-image-processing d5f023a
git checkout -b refactor/image-processing-stage-b
git add settings.json settings.local.json.example README.md ARCHITECTURE.md HANDOFF.md REFACTORING_CHANGELOG.md image_processor/config.py image_processor/database.py image_processor/naming.py image_processor/processor.py image_processor/cli.py image_processor/image_policy.py tests/test_database.py tests/test_workflow.py tests/test_stage_b.py tests/color_vectors.json tests/image_policy_vectors.json
git diff --cached --name-only
git commit -m "Stage B: exact input paths, reprocess, config overrides, main-gallery-count-v1 default"
```

Never stage `settings.local.json` or `data/`. Do not push/merge without
explicit approval. Note: the working tree currently contains the Stage B
changes on top of `main` @ `d5f023a`; creating the branch above moves them
onto the dedicated branch, and the baseline tag preserves the pre-refactor
commit.

## Rollback

- Behavior rollback without code changes: set
  `"image_policy": {"mode": "legacy"}` (and, only if ever needed,
  `"paths": {"allow_fuzzy_match": true}`) in `settings.local.json`.
- Code rollback: restore tracked files from the baseline tag
  (`git restore --source baseline/pre-refactor-2026-12-31-image-processing -- .`
  on the Stage B branch) or from the D-004 backup folder above; restore
  `settings.local.json` from the same backup if needed. Ignored `data/`
  and user files are never deleted by rollback.

---

# Stage C / C5 — Profile-driven images (2026-12-31)

- Backup before any edit (40 files: code, tests, docs, `settings.json`;
  no `.env`, secrets, `.git`, caches, `settings.local.json` or `data/`):
  `StageC_Backups\image-processing-stageb-verified-before-c5-image-profiles-20261231`.
- Image role, filename template, input labels and named policy now come
  from `profiles/<profile_id>.json` (`catalog.images`, C1 schema 4.5),
  selected by `--profile` or `image_profile.profile_id`; default
  `luxbaz_handbag` keeps `main-gallery-count-v1` / `legacy` behaviour
  exactly. New named policies: `generic-gallery-v1` and
  `variation-image-v1` (binding to product, gallery or an arbitrary
  variation combination). Generic WebP conversion unchanged.
- Manifest role/binding fields are additive; existing consumers ignore
  them. Builder/Product Import consumption is a later wave; no other
  project and no `Common Data` was touched, and no live site contact.
- Tests on the agent VM: **141 passed** (133 Stage B + 8 new C5 tests in
  `tests/test_stage_c_c5.py`, `pathlib` paths for Windows). Owner re-runs
  `python -m pytest -q` on the PC, then commits/pushes with the baseline
  tag (exact commands in the C5 report).

---

# Stage C / C8 — End-to-end dry scenarios (2026-12-31)

- Backup before any edit (code, tests, docs, profiles, `settings.json`;
  no `.env`, secrets, `.git`, caches, `settings.local.json` or `data/`):
  `StageC_Backups\image-processing-c5-verified-before-c8-end-to-end-20261231`.
- Dry synthetic scenarios: mobile accessories (simple + model-bound
  variable product) and shoes (colour-bound photos for a colour+size
  product), plus the `luxbaz_handbag` regression freeze. No live site
  contact; no other project and no `Common Data` touched from here.
- Leaks fixed in this project: `example_shoes` binding aligned to
  colour-only (revision 2, same selector as Import Builder); generic
  profiles no longer need the Luxbaz colour sections in
  `settings.json` (Luxbaz workflow checks them explicitly first).
- Registered limitations: Excel report schema / empty legacy manifest
  colour fields stay Luxbaz-shaped; default profile stays
  `luxbaz_handbag` (new stores pass `--profile`); input attribute
  values must be enumerated in the profile.
- Tests on the agent VM: **145 passed** (141 pre-C8 green + 4 new C8
  tests in `tests/test_stage_c_c8.py`, `pathlib` paths). Owner re-runs
  `python -m pytest -q` on the PC, then commits/pushes (exact commands
  in the C8 report).
