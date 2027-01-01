"""Merged process workflow: Persian filename labels, color matching and final
WebP conversion in a single stage.

Outputs are written directly as validated site-ready WebP files named
``<product-code>_<Color>[_<View>][_NN].webp``.

Stage C / C5: the image role, filename template, input labels and named
policy come from the selected profile (``profiles/<profile_id>.json``,
``--profile``).  ``luxbaz_handbag`` keeps the behaviour below exactly;
``generic-gallery-v1`` / ``variation-image-v1`` profiles need no color name
and no Luxbaz ``Main`` rule, bind each image to the product, its gallery or
an arbitrary variation combination, and add ``profile_id`` / ``image_policy``
/ ``role`` / ``binding`` to the manifest additively (old consumers ignore
the new fields).  The generic WebP conversion is unchanged.

Declared-image rule: a product with no declared image passes this stage
without error (it is built without an image downstream); a declared
image that is missing, corrupt or cannot be bound to its variation
combination gets a clear ``held:`` report row (simple Persian for the
operator) and exit code 1 for that product, while other products
continue and healthy outputs already written stay in place, so a rerun
only completes what is left.  Only the image a store policy itself
requires (role ``min`` / Luxbaz ``Main``) is an error when undeclared.

Stage B (ECOSYSTEM_CONTRACT 1.1.1): ``process(..., reprocess=True)`` reruns
already-recorded sources in place; the default ``main-gallery-count-v1``
image policy preflights each product's effective layout (existing files +
manifest + planned outputs, union by output path) and holds a product with
zero/multiple ``Main`` or multiple ``Gallery_01`` without writing anything
for it. ``image_policy.mode = "legacy"`` restores the previous behavior.
"""
from __future__ import annotations

import logging
import re
from dataclasses import replace as _dc_replace
from pathlib import Path

from .color_detection import detect_color, load_for_color, object_rgb
from .color_math import color_distance, rgb_hex
from .color_naming import assign_colors, canonical_color
from .config import LEGACY_COLOR_SECTIONS, Config, ensure_separate_output
from .converter import convert_file, validate_webp
from .database import load_color_entries, load_database, require_inputs
from .image_policy import count_verdict, effective_layout
from .manifest import load_manifest, manifest_records, save_manifest, source_key
from .profile import ImageProfile, resolve_variation_roles
from .naming import (
    build_standard_stem,
    color_filename_token,
    compile_color_patterns,
    parse_filename,
)
from .report import write_color_report
from .text import norm_code, slug

logger = logging.getLogger(__name__)


def find_ai_edited_sources(config: Config) -> list[Path]:
    ai_edited_root = config.ai_edited_dir
    if not ai_edited_root.exists():
        logger.info(
            "پوشه عکس‌ها پیدا نشد؛ عکسی اعلام نشده است و مرحله عکس "
            f"بدون خطا رد می‌شود: {ai_edited_root}"
        )
        return []
    supported = {ext.lower() for ext in config.files["supported_extensions"]}
    return [
        p
        for p in sorted(ai_edited_root.rglob("*"))
        if p.is_file() and p.suffix.lower() in supported
    ]


def _glob_escape(text: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", text)


def _name_taken(
    out: str,
    folder: str,
    existing_stems: set[str],
    config: Config,
    *,
    planned_stems: set[str] | None = None,
    own_key: str = "",
    own_stem: str = "",
    own_filename: str = "",
    stem_owners: dict[str, set[str]] | None = None,
) -> bool:
    """True when ``out`` collides with another source's output.

    A reprocessed source's own prior output (same stem/file, owned only by
    itself) is not a collision, so it is replaced in place without ``_02``.
    """
    if planned_stems and out in planned_stems:
        return True
    if out in existing_stems:
        owners = (stem_owners or {}).get(out, set())
        if not (out == own_stem and owners == {own_key}):
            return True
    target = config.final_dir / folder
    if target.exists():
        matches = list(target.glob(f"{_glob_escape(out)}.*"))
        if matches and not all(p.name == own_filename for p in matches):
            return True
    return False


def _auto_color_tokens(entries: list[tuple[str, str]], config: Config) -> dict[str, str]:
    """Map internal canonical auto-detected color names to filename tokens."""
    tokens: dict[str, str] = {}
    exact: dict[str, str] = {}
    for _persian, english in entries:
        canonical = canonical_color(slug(english), config)
        color_token = color_filename_token(english, config.color_name_overrides)
        tokens.setdefault(canonical, color_token)
        if slug(english) == canonical:
            exact.setdefault(canonical, color_token)
    tokens.update(exact)
    return tokens


def _convert_to_webp(src: Path, dest: Path, config: Config) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f"{dest.stem}.part.webp")
    try:
        convert_file(src, tmp, config)
        validate_webp(tmp)
        tmp.replace(dest)
    finally:
        if tmp.exists():
            tmp.unlink()


def _output_healthy(path: Path) -> bool:
    """True only for an existing, non-empty, decodable WebP output."""
    try:
        if not path.is_file() or path.stat().st_size == 0:
            return False
        validate_webp(path)
    except Exception:
        return False
    return True


def _prior_healthy(entry, output_root: Path) -> bool:
    return bool(
        isinstance(entry, dict)
        and entry.get("output")
        and _output_healthy(output_root / str(entry["output"]))
    )


def _stale_keys(manifest: dict, output_root: Path) -> set[str]:
    """Manifest keys whose recorded output is missing or corrupt.

    A corrupt output is stale exactly like a missing one: with its
    source still present a rerun regenerates only that image; without
    the source it is a declared-but-missing image and is held.
    """
    return {
        key
        for key, entry in manifest.items()
        if not _prior_healthy(entry, output_root)
    }


def _held_declared_row(sku: str, filename: str, problem: str):
    """Clear held row: simple Persian for the operator, held: for import."""
    return (
        sku,
        filename,
        "held: نگه داشته شود — عکس اعلام‌شده پیدا نشد، خراب است یا به "
        f"ترکیب محصول وصل نمی‌شود ({problem})؛ محصول {sku or filename} "
        "قبل از ایمپورت ساخته نشود؛ عکس را درست کنید و دوباره اجرا کنید",
    )


def _declared_missing_rows(manifest, stale_keys, sources, config):
    """Held rows for manifest-declared images whose source is gone too.

    The manifest entry is kept (not silently dropped), so every rerun
    reports the same hold until the source image is restored; restoring
    it makes the entry stale-with-source and a rerun regenerates it.
    """
    present = {source_key(src, config) for src in sources}
    rows = []
    for key in sorted(stale_keys):
        if key in present:
            continue  # rerun regenerates it from the declared source
        entry = manifest.get(key)
        sku = _entry_sku(entry) or (
            key.rsplit("/", 1)[0] if "/" in key else ""
        )
        output = entry.get("output", "") if isinstance(entry, dict) else ""
        rows.append(_held_declared_row(
            sku, key,
            f"declared image missing or corrupt: source '{key}'"
            + (f", output '{output}'" if output else ", no output recorded"),
        ))
    return rows


def _healthy_records(manifest: dict, output_root: Path) -> list[dict]:
    """Report records for healthy outputs only (never missing/corrupt)."""
    stale = _stale_keys(manifest, output_root)
    return manifest_records(
        {k: v for k, v in manifest.items() if k not in stale}
    )


def select_pending(
    sources: list[Path],
    manifest: dict,
    config: Config,
    *,
    reprocess: bool = False,
    stale_keys: set[str] | None = None,
) -> list[Path]:
    """Sources to process this run (default skip vs explicit reprocess)."""
    stale = stale_keys or set()
    if reprocess:
        return sorted(sources)
    return [
        src
        for src in sorted(sources)
        if source_key(src, config) not in manifest
        or source_key(src, config) in stale
    ]


def _entry_sku(entry) -> str:
    if not isinstance(entry, dict):
        return ""
    if entry.get("code"):
        return str(entry["code"])
    output = str(entry.get("output", "")).replace("\\", "/")
    return output.split("/")[0] if "/" in output else ""


def _luxbaz_role(view: str) -> str:
    return {"Main": "featured", "Gallery_01": "gallery"}.get(view, "variation")


def _entry_role_binding(entry: dict, profile: ImageProfile):
    """Role/binding of a manifest entry, tolerating absent optional fields.

    Entries written before role/binding existed carry only output/code
    (plus maybe view/featured/color); infer from those instead of
    treating a healthy existing image as if it were not there.
    """
    binding = entry.get("binding") or {}
    attributes = dict(binding.get("attributes") or {})
    if not attributes and entry.get("color") and "color" in profile.binding_selector:
        attributes = {"color": str(entry["color"])}
    role = str(entry.get("role") or "")
    if not role:
        view = str(entry.get("view") or "")
        if entry.get("featured") or view == "Main":
            role = "featured"
        elif view == "Gallery_01":
            role = "gallery"
        elif attributes:
            role = "variation"
        else:
            role = profile.default_role
    return role, attributes


def _process_profile(sources, config, profile: ImageProfile, *, reprocess=False) -> int:
    """Generic-gallery / variation-image policies (Stage C C5).

    No product database, color mapping or color detection is consulted:
    labels, roles, the filename template and role-count holds all come
    from the profile.  Conversion to WebP is the existing generic one.
    """
    ensure_separate_output(
        config.ai_edited_dir, config.final_dir,
        "ai-edited input", "site-ready output",
    )
    if profile.encoding:
        encoding = dict(config.encoding)
        encoding.update(profile.encoding)
        config = config.with_sections(encoding=encoding)
    output_root = config.final_dir
    output_root.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(config)
    ai_edited_root = config.ai_edited_dir
    logger.info(
        f"profile {profile.profile_id} (revision {profile.profile_revision}): "
        f"image policy {profile.policy}"
    )
    stale_keys = _stale_keys(manifest, output_root)
    existing_stems = {
        Path(entry["output"]).stem
        for key, entry in manifest.items()
        if key not in stale_keys and isinstance(entry, dict) and entry.get("output")
    }
    stem_owners: dict[str, set[str]] = {}
    for key, entry in manifest.items():
        if key not in stale_keys and isinstance(entry, dict) and entry.get("output"):
            stem_owners.setdefault(Path(entry["output"]).stem, set()).add(key)
    pending = select_pending(
        sources, manifest, config, reprocess=reprocess, stale_keys=stale_keys
    )
    logger.info(
        f"found {len(sources)} image(s) in {ai_edited_root.name}, "
        f"{len(pending)} new ({len(sources) - len(pending)} already in manifest)"
        + (" [reprocess]" if reprocess else "")
    )
    declared_missing = _declared_missing_rows(
        manifest, stale_keys, sources, config)
    if not pending:
        logger.info("process: no new images.")
        records = _healthy_records(manifest, output_root)
        report_ok = True
        if records or declared_missing:
            report_ok = write_color_report(records, declared_missing, config)
        if declared_missing:
            logger.warning(
                "نگه داشته شود: عکس اعلام‌شده پیدا نشد یا خراب است؛ "
                "محصول مربوطه قبل از ایمپورت ساخته نشود. جزئیات در "
                "شیت missing گزارش است."
            )
        return 1 if declared_missing or not report_ok else 0

    total = len(pending)
    done = 0
    failed = []
    held_rows = list(declared_missing)
    stale_rows = []
    held_skus: set[str] = {row[0] for row in declared_missing}
    planned_stems: set[str] = set()
    groups: dict[Path, list[Path]] = {}
    for src in sorted(pending):
        groups.setdefault(src.parent, []).append(src)

    for folder, files in groups.items():
        folder_name = folder.name
        if folder == ai_edited_root:
            for src in files:
                done += 1
                problem = "not inside a product-code folder"
                logger.warning(
                    f"[{done}/{total}] held ({problem}): {src.name}"
                )
                failed.append(("", src.name, problem))
                held_rows.append(_held_declared_row("", src.name, problem))
            continue
        items = []
        for src in files:
            parsed = profile.parse_filename(src.stem)
            if parsed.problem:
                done += 1
                logger.warning(
                    f"[{done}/{total}] skipped ({parsed.problem}): "
                    f"{source_key(src, config)}"
                )
                failed.append((folder_name, src.name, parsed.problem))
                if not _prior_healthy(
                        manifest.get(source_key(src, config)), output_root):
                    held_rows.append(_held_declared_row(
                        folder_name, src.name, parsed.problem))
                    held_skus.add(folder_name)
                continue
            key = source_key(src, config)
            prior = manifest.get(key)
            items.append({
                "src": src, "key": key, "parsed": parsed, "error": "",
                "prior_output": (
                    str(prior.get("output", "")) if isinstance(prior, dict) else ""
                ),
            })
        group_planned: set[str] = set()
        for item in items:
            parsed = item["parsed"]
            own_stem = Path(item["prior_output"]).stem if item["prior_output"] else ""
            own_filename = (
                Path(item["prior_output"]).name if item["prior_output"] else ""
            )
            base = profile.output_stem(folder_name, parsed)
            stem, seq = base, 2
            while _name_taken(
                stem, folder_name, existing_stems, config,
                planned_stems=planned_stems | group_planned,
                own_key=item["key"], own_stem=own_stem,
                own_filename=own_filename, stem_owners=stem_owners,
            ):
                stem = f"{base}_{seq:02d}"
                seq += 1
            group_planned.add(stem)
            item.update(
                stem=stem,
                dest=output_root / folder_name / f"{stem}.webp",
                rel=f"{folder_name}/{stem}.webp",
            )
        # Front + side of one colour: exactly one variation image,
        # the rest gallery.  Resolve over existing manifest entries
        # plus the planned items, then demote planned extras before
        # the role-count preflight and the manifest write.  Existing
        # manifest entries are not rewritten; the builder applies
        # the same rule when consuming an older manifest.
        pending_keys = {source_key(src, config) for src in files}
        existing_entries = [
            entry for key, entry in manifest.items()
            if key not in pending_keys and key not in stale_keys
            and isinstance(entry, dict) and entry.get("output")
            and entry.get("profile_id") in (None, "", profile.profile_id)
            and _entry_sku(entry) == folder_name
        ]
        combined = []
        for entry in existing_entries:
            role, attributes = _entry_role_binding(entry, profile)
            combined.append({"role": role,
                             "view": str(entry.get("view") or ""),
                             "attributes": attributes})
        combined += [
            {"role": item["parsed"].role, "view": item["parsed"].view,
             "attributes": dict(item["parsed"].attributes)}
            for item in items
        ]
        resolved = resolve_variation_roles(combined)
        for item, role in zip(items, resolved[len(existing_entries):]):
            if role != item["parsed"].role:
                item["parsed"] = _dc_replace(item["parsed"], role=role)
        # Role-count preflight over manifest (same profile) + planned.
        effective = [
            {"role": role, "attributes": entry["attributes"]}
            for role, entry in zip(resolved, combined)
        ]
        violations = profile.role_violations(effective)
        if violations:
            held_skus.add(folder_name)
            problem = (
                f"held: {profile.policy} role policy for {folder_name}: "
                + "; ".join(violations)
                + "; existing files are not changed"
            )
            held_rows.append((folder_name, "", problem))
            logger.warning(f"held {folder_name}: {problem}")
            done += len(items)
            continue
        planned_stems |= group_planned
        for item in items:
            src, key, parsed = item["src"], item["key"], item["parsed"]
            done += 1
            try:
                _convert_to_webp(src, item["dest"], config)
            except Exception as exc:
                message = f"could not convert image: {exc}"
                logger.error(f"[{done}/{total}] ERROR {key}: {message}")
                failed.append((folder_name, src.name, message))
                if not _prior_healthy(manifest.get(key), output_root):
                    held_rows.append(_held_declared_row(
                        folder_name, src.name, message))
                    held_skus.add(folder_name)
                continue
            if (
                item["prior_output"] and item["prior_output"] != item["rel"]
                and (output_root / item["prior_output"]).exists()
            ):
                logger.warning(
                    f"stale output left in place for {folder_name}: "
                    f"{item['prior_output']} (replaced by {item['rel']}); "
                    "remove it manually if unwanted"
                )
                stale_rows.append(
                    (folder_name, "", f"stale output: {item['prior_output']}")
                )
            entry = {
                "output": item["rel"],
                "code": folder_name,
                "color": "",
                "detected": "",
                "hex": "",
                "featured": parsed.role == "featured",
                "view": parsed.view,
                "color_source": "profile",
                "matched": True,
                "distance": None,
                "uncertain": False,
                "allowed": "",
                "profile_id": profile.profile_id,
                "image_policy": profile.policy,
                "role": parsed.role,
                "binding": profile.binding(folder_name, parsed),
            }
            entry.update(profile.alt_title(folder_name, parsed))
            manifest[key] = entry
            existing_stems.add(item["stem"])
            stem_owners.setdefault(item["stem"], set()).add(key)
            save_manifest(manifest, config)
            logger.info(
                f"[{done}/{total} {done / total * 100:.0f}%] {key} -> "
                f"{output_root.name}/{item['dest'].relative_to(output_root)}"
            )
    save_manifest(manifest, config)
    records = _healthy_records(manifest, output_root)
    report_ok = write_color_report(
        records, failed + held_rows + stale_rows, config)
    logger.info(
        f"color report: {config.color_report_path.name} "
        f"({len(records)} image(s), "
        f"{len(failed) + len(held_rows) + len(stale_rows)} problem(s))"
    )
    if held_rows or not report_ok:
        logger.warning(
            "نگه داشته شود: محصول‌های دارای ردیف held در شیت missing "
            "گزارش، قبل از ایمپورت ساخته نشوند؛ بقیه ادامه پیدا کردند. "
            f"(process: {len(held_rows)} held row(s) under {profile.policy})"
        )
        return 1
    logger.info("[100%] process: all images done.")
    return 0


def process(sources: list[Path], config: Config, *, reprocess: bool = False) -> int:
    """Process AI-edited sources. Returns 1 when any product was held, else 0."""
    profile = config.image_profile  # invalid profile: fail before anything
    if profile.is_generic:
        return _process_profile(sources, config, profile, reprocess=reprocess)
    if not profile.is_luxbaz:
        raise SystemExit(
            f"profile {profile.profile_id!r} uses policy {profile.policy!r}, "
            "which needs the Luxbaz color workflow; select a "
            "generic-gallery-v1 or variation-image-v1 profile, or "
            "luxbaz_handbag; nothing was processed"
        )
    policy_mode = config.image_policy_mode  # unknown mode: fail before anything
    if policy_mode not in ("main-gallery-count-v1", "legacy"):
        raise SystemExit(
            f"image_policy.mode={policy_mode!r} needs a matching profile "
            "(--profile <profile_id>); nothing was processed"
        )
    missing_sections = [
        section for section in LEGACY_COLOR_SECTIONS
        if not config.settings.get(section)
    ]
    if missing_sections:
        raise SystemExit(
            "luxbaz_handbag workflow needs the legacy color settings "
            f"section(s) {', '.join(missing_sections)} in settings.json; "
            "nothing was processed"
        )
    config = require_inputs(config)
    ensure_separate_output(
        config.ai_edited_dir,
        config.final_dir,
        "ai-edited input",
        "site-ready output",
    )
    if policy_mode == "legacy":
        logger.info(
            "image_policy.mode=legacy: main-gallery count holds are disabled "
            "(explicit opt-in rollback)"
        )
    output_root = config.final_dir
    output_root.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(config)
    ai_edited_root = config.ai_edited_dir
    assignment_penalty = float(config.color_detection.get("assignment_penalty", 18))

    # An output deleted by hand (or corrupt) must be produced again from
    # its declared source.  A stale entry whose source is also gone is a
    # declared-but-missing image: it is held and its manifest entry is
    # kept, never silently dropped.
    stale_keys = _stale_keys(manifest, output_root)
    if stale_keys and not reprocess:
        logger.info(
            f"{len(stale_keys)} output file(s) missing or corrupt on disk, "
            "they will be processed again when their source is present"
        )

    existing_stems = {
        Path(entry["output"]).stem
        for key, entry in manifest.items()
        if key not in stale_keys and isinstance(entry, dict) and entry.get("output")
    }
    stem_owners: dict[str, set[str]] = {}
    for key, entry in manifest.items():
        if key not in stale_keys and isinstance(entry, dict) and entry.get("output"):
            stem_owners.setdefault(Path(entry["output"]).stem, set()).add(key)

    pending = select_pending(
        sources, manifest, config, reprocess=reprocess, stale_keys=stale_keys
    )
    logger.info(
        f"found {len(sources)} image(s) in {ai_edited_root.name}, "
        f"{len(pending)} new ({len(sources) - len(pending)} already in manifest)"
        + (" [reprocess]" if reprocess else "")
    )

    logger.info("reading product database and color mapping...")
    products, missing = load_database(config)
    no_ref = sorted(
        {raw for _, raw, problem in missing if problem.startswith("no reference color")}
    )
    if no_ref:
        logger.warning(
            "warning: these colors have no reference color and cannot be matched "
            f"(add them to color_refs in settings.json): {', '.join(no_ref)}"
        )
    entries = load_color_entries(config)
    color_patterns = compile_color_patterns(entries)
    auto_tokens = _auto_color_tokens(entries, config)

    declared_missing = _declared_missing_rows(
        manifest, stale_keys, sources, config)
    if not pending:
        logger.info("process: no new images.")
        records = _healthy_records(manifest, output_root)
        report_ok = True
        if records or missing or declared_missing:
            report_ok = write_color_report(
                records, missing + declared_missing, config)
            logger.info(
                f"color report: {config.color_report_path.name} "
                f"({len(records)} image(s), "
                f"{len(missing) + len(declared_missing)} problem(s))"
            )
        if declared_missing:
            logger.warning(
                "نگه داشته شود: عکس اعلام‌شده پیدا نشد یا خراب است؛ "
                "محصول مربوطه قبل از ایمپورت ساخته نشود. جزئیات در "
                "شیت missing گزارش است."
            )
        return 1 if declared_missing or not report_ok else 0

    total = len(pending)
    done = 0
    announced = set()
    no_colors = []
    failed = []
    held_rows = list(declared_missing)
    stale_rows = []
    held_skus: set[str] = {row[0] for row in declared_missing}
    planned_stems: set[str] = set()
    supported_exts = {
        ext.lower() for ext in config.files["supported_extensions"]
    } | {".webp"}

    groups: dict[Path, list[Path]] = {}
    for src in sorted(pending):
        groups.setdefault(src.parent, []).append(src)

    for folder, files in groups.items():
        folder_name = folder.name
        if folder == ai_edited_root:
            for src in files:
                done += 1
                problem = "not inside a product-code folder"
                logger.warning(
                    f"[{done}/{total}] held ({problem}): {src.name}"
                )
                failed.append(("", src.name, problem))
                held_rows.append(_held_declared_row("", src.name, problem))
            continue
        code = norm_code(folder_name)
        allowed = products.get(code, [])
        allowed_names = {name for name, _ in allowed}

        if folder_name not in announced:
            announced.add(folder_name)
            if allowed:
                names = ", ".join(name for name, _ in allowed)
                logger.info(f"colors for {folder_name} (from product list): {names}")
            elif code in products:
                # Minimal Excel: the product is declared but carries no
                # color list (column or cell absent).  That is not an
                # error and not a held product; the filename/detected
                # color is used exactly as before.
                logger.info(
                    f"colors for {folder_name}: no color list in the "
                    "minimal Excel, using filename/detected color"
                )
            else:
                reason = "code not found in database"
                no_colors.append((folder_name, "", reason))
                logger.info(f"colors for {folder_name}: {reason}, using detected color")

        items = []
        for src in files:
            parsed = parse_filename(src.stem, color_patterns)
            if parsed.problem:
                done += 1
                logger.warning(
                    f"[{done}/{total}] skipped ({parsed.problem}): "
                    f"{source_key(src, config)}"
                )
                failed.append((folder_name, src.name, parsed.problem))
                if not _prior_healthy(
                        manifest.get(source_key(src, config)), output_root):
                    held_rows.append(_held_declared_row(
                        folder_name, src.name, parsed.problem))
                    held_skus.add(folder_name)
                continue
            key = source_key(src, config)
            prior = manifest.get(key)
            items.append(
                {
                    "src": src,
                    "key": key,
                    "parsed": parsed,
                    "rgb": None,
                    "detected": "",
                    "hexcode": "",
                    "assigned": None,
                    "error": "",
                    "prior_output": (
                        str(prior.get("output", ""))
                        if isinstance(prior, dict)
                        else ""
                    ),
                }
            )

        # Images without a Persian color in the filename use the existing
        # automatic detection / assignment method (unchanged).
        auto_items = [item for item in items if not item["parsed"].color_english]
        if allowed and len(allowed) == 1:
            for item in auto_items:
                item["assigned"] = allowed[0][0]
        elif auto_items:
            analyzed = []
            for item in auto_items:
                try:
                    img, alpha = load_for_color(item["src"], config)
                    rgb = object_rgb(img, alpha, config)
                    item["rgb"] = rgb
                    item["detected"] = detect_color(img, alpha, config)
                    item["hexcode"] = rgb_hex(rgb)
                    analyzed.append(item)
                except Exception as exc:  # unreadable/corrupt image: report and go on
                    item["error"] = f"could not read image: {exc}"
            colors = assign_colors([item["rgb"] for item in analyzed], allowed, config)
            for item, assigned in zip(analyzed, colors):
                item["assigned"] = assigned

        # --- plan every item (color, token, output path) before any write ---
        group_planned: set[str] = set()
        for item in items:
            if item["error"]:
                continue
            parsed = item["parsed"]
            if parsed.color_english:
                color_name = parsed.color_english
                internal = canonical_color(slug(color_name), config)
                color_token = color_filename_token(
                    color_name, config.color_name_overrides
                )
                origin = "filename"
                matched = internal in allowed_names
                distance = None
                uncertain = False
                logger.info(
                    f"    color: {parsed.color_persian} -> {color_name} (from filename)"
                )
            elif len(allowed) == 1:
                color_name = allowed[0][0]
                internal = color_name
                color_token = auto_tokens.get(
                    internal,
                    color_filename_token(color_name, config.color_name_overrides),
                )
                origin = "product list"
                matched = True
                distance = None
                uncertain = False
            else:
                assigned = item["assigned"]
                color_name = assigned or item["detected"]
                internal = color_name
                color_token = auto_tokens.get(
                    internal,
                    color_filename_token(color_name, config.color_name_overrides),
                )
                origin = "auto detected"
                matched = color_name in allowed_names
                ref_by_name = {name: ref for name, ref in allowed}
                rgb = item["rgb"]
                distance = (
                    color_distance(rgb, ref_by_name[color_name], config)
                    if rgb is not None and color_name in ref_by_name
                    else None
                )
                uncertain = distance is not None and distance > assignment_penalty
                if rgb is not None:
                    logger.info(
                        f"    color: rgb{tuple(int(round(c)) for c in rgb)} "
                        f"detected {item['detected']} -> {color_name}"
                        + (f"  [check: distance {distance:.1f}]" if uncertain else "")
                    )
            view = parsed.view
            prior_output = item["prior_output"]
            own_stem = Path(prior_output).stem if prior_output else ""
            own_filename = Path(prior_output).name if prior_output else ""
            base = build_standard_stem(folder_name, color_token, view)
            stem = base
            seq = 2
            while _name_taken(
                stem,
                folder_name,
                existing_stems,
                config,
                planned_stems=planned_stems | group_planned,
                own_key=item["key"],
                own_stem=own_stem,
                own_filename=own_filename,
                stem_owners=stem_owners,
            ):
                stem = build_standard_stem(folder_name, color_token, view, seq)
                seq += 1
            group_planned.add(stem)
            item.update(
                color_name=color_name,
                internal=internal,
                color_token=color_token,
                origin=origin,
                matched=matched,
                distance=distance,
                uncertain=uncertain,
                view=view,
                stem=stem,
                dest=output_root / folder_name / f"{stem}.webp",
                rel=f"{folder_name}/{stem}.webp",
            )

        # --- main-gallery-count-v1 preflight (default policy) ---
        if policy_mode == "main-gallery-count-v1":
            sku_dir = output_root / folder_name
            existing_files = (
                [
                    f"{folder_name}/{p.name}"
                    for p in sorted(sku_dir.iterdir())
                    if p.is_file() and p.suffix.lower() in supported_exts
                    and _output_healthy(p)
                ]
                if sku_dir.is_dir()
                else []
            )
            pending_keys = {source_key(src, config) for src in files}
            manifest_outputs = [
                (str(entry["output"]), str(entry.get("view", "")))
                for key, entry in manifest.items()
                if key not in pending_keys and key not in stale_keys
                and isinstance(entry, dict)
                and entry.get("output")
                and _entry_sku(entry) == folder_name
            ]
            planned_outputs = [
                (item["rel"], item["view"]) for item in items if not item["error"]
            ]
            verdict = count_verdict(
                effective_layout(existing_files, manifest_outputs, planned_outputs)
            )
            if verdict.held:
                held_skus.add(folder_name)
                problem = verdict.held_problem(folder_name)
                held_rows.append((folder_name, "", problem))
                logger.warning(f"held {folder_name}: {problem}")
                for item in items:
                    done += 1
                    if item["error"]:
                        logger.error(
                            f"[{done}/{total}] ERROR {item['key']}: {item['error']}"
                        )
                        failed.append((folder_name, item["src"].name, item["error"]))
                        if not _prior_healthy(
                                manifest.get(item["key"]), output_root):
                            held_rows.append(_held_declared_row(
                                folder_name, item["src"].name, item["error"]))
                continue
        planned_stems |= group_planned

        for item in items:
            src = item["src"]
            done += 1
            key = item["key"]
            if item["error"]:
                logger.error(f"[{done}/{total}] ERROR {key}: {item['error']}")
                failed.append((folder_name, src.name, item["error"]))
                if not _prior_healthy(manifest.get(key), output_root):
                    held_rows.append(_held_declared_row(
                        folder_name, src.name, item["error"]))
                    held_skus.add(folder_name)
                continue
            dest = item["dest"]
            try:
                _convert_to_webp(src, dest, config)
            except Exception as exc:
                # A prior valid entry/output stays intact on failure; with
                # no healthy prior output the declared image is held.
                message = f"could not convert image: {exc}"
                logger.error(f"[{done}/{total}] ERROR {key}: {message}")
                failed.append((folder_name, src.name, message))
                if not _prior_healthy(manifest.get(key), output_root):
                    held_rows.append(_held_declared_row(
                        folder_name, src.name, message))
                    held_skus.add(folder_name)
                continue

            prior_output = item["prior_output"]
            if (
                prior_output
                and prior_output != item["rel"]
                and (output_root / prior_output).exists()
            ):
                logger.warning(
                    f"stale output left in place for {folder_name}: {prior_output} "
                    f"(replaced by {item['rel']}); remove it manually if unwanted"
                )
                stale_rows.append(
                    (folder_name, "", f"stale output: {prior_output}")
                )
            manifest[key] = {
                "output": item["rel"],
                "code": folder_name,
                "color": item["color_name"],
                "detected": item["detected"],
                "hex": item["hexcode"],
                "featured": item["view"] == "Main",
                "view": item["view"],
                "color_source": item["origin"],
                "matched": item["matched"],
                "distance": (
                    None if item["distance"] is None else round(item["distance"], 2)
                ),
                "uncertain": item["uncertain"],
                "allowed": ", ".join(name for name, _ in allowed),
                # Stage C C5, additive: old consumers ignore these fields.
                "profile_id": profile.profile_id,
                "image_policy": policy_mode,
                "role": _luxbaz_role(item["view"]),
                "binding": {
                    "type": "variation",
                    "sku": folder_name,
                    "attributes": {"color": item["color_name"]},
                },
            }
            existing_stems.add(item["stem"])
            stem_owners.setdefault(item["stem"], set()).add(key)
            save_manifest(manifest, config)  # save progress after every image
            logger.info(
                f"[{done}/{total} {done / total * 100:.0f}%] {key} -> "
                f"{output_root.name}/{dest.relative_to(output_root)}"
            )

    save_manifest(manifest, config)
    missing = missing + no_colors + failed + held_rows + stale_rows
    records = _healthy_records(manifest, output_root)
    report_ok = write_color_report(records, missing, config)
    logger.info(
        f"color report: {config.color_report_path.name} "
        f"({len(records)} image(s), {len(missing)} problem(s))"
    )
    if held_rows or not report_ok:
        logger.warning(
            "نگه داشته شود: محصول‌های دارای ردیف held در شیت missing "
            "گزارش، قبل از ایمپورت ساخته نشوند؛ بقیه ادامه پیدا کردند. "
            f"(process: {len(held_rows)} held row(s))"
        )
        return 1
    logger.info("[100%] process: all images done.")
    return 0
