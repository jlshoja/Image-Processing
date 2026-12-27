"""Merged process workflow: Persian filename labels, color matching and final
WebP conversion in a single stage.

Outputs are written directly as validated site-ready WebP files named
``<product-code>_<Color>[_<View>][_NN].webp``.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from .color_detection import detect_color, load_for_color, object_rgb
from .color_math import color_distance, rgb_hex
from .color_naming import assign_colors, canonical_color
from .config import Config, ensure_separate_output
from .converter import convert_file, validate_webp
from .database import load_color_entries, load_database, require_inputs
from .manifest import load_manifest, manifest_records, save_manifest, source_key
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
        raise SystemExit(f"ai-edited folder not found: {ai_edited_root}")
    supported = {ext.lower() for ext in config.files["supported_extensions"]}
    return [
        p
        for p in sorted(ai_edited_root.rglob("*"))
        if p.is_file() and p.suffix.lower() in supported
    ]


def _glob_escape(text: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", text)


def _name_taken(out: str, folder: str, existing_stems: set[str], config: Config) -> bool:
    if out in existing_stems:
        return True
    target = config.final_dir / folder
    return target.exists() and any(target.glob(f"{_glob_escape(out)}.*"))


def _auto_color_tokens(entries: list[tuple[str, str]], config: Config) -> dict[str, str]:
    """Map internal canonical auto-detected color names to filename tokens."""
    tokens: dict[str, str] = {}
    exact: dict[str, str] = {}
    for _persian, english in entries:
        canonical = canonical_color(slug(english), config)
        token = color_filename_token(english)
        tokens.setdefault(canonical, token)
        if slug(english) == canonical:
            exact.setdefault(canonical, token)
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


def process(sources: list[Path], config: Config) -> None:
    config = require_inputs(config)
    ensure_separate_output(
        config.ai_edited_dir,
        config.final_dir,
        "ai-edited input",
        "site-ready output",
    )
    output_root = config.final_dir
    output_root.mkdir(parents=True, exist_ok=True)
    manifest = load_manifest(config)
    ai_edited_root = config.ai_edited_dir
    assignment_penalty = float(config.color_detection.get("assignment_penalty", 18))

    # an output that was deleted by hand must be produced again
    stale = [
        key
        for key, entry in manifest.items()
        if not (
            isinstance(entry, dict)
            and entry.get("output")
            and (output_root / entry["output"]).exists()
        )
    ]
    for key in stale:
        manifest.pop(key)
    if stale:
        logger.info(
            f"{len(stale)} output file(s) missing on disk, they will be processed again"
        )

    existing_stems = {Path(entry["output"]).stem for entry in manifest.values()}
    pending = [src for src in sorted(sources) if source_key(src, config) not in manifest]
    logger.info(
        f"found {len(sources)} image(s) in {ai_edited_root.name}, "
        f"{len(pending)} new ({len(sources) - len(pending)} already in manifest)"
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

    if not pending:
        logger.info("process: no new images.")
        records = manifest_records(manifest)
        if records:
            write_color_report(records, missing, config)
            logger.info(
                f"color report: {config.color_report_path.name} "
                f"({len(records)} image(s), {len(missing)} missing color(s))"
            )
        return

    total = len(pending)
    done = 0
    announced = set()
    no_colors = []
    failed = []

    groups: dict[Path, list[Path]] = {}
    for src in sorted(pending):
        groups.setdefault(src.parent, []).append(src)

    for folder, files in groups.items():
        folder_name = folder.name
        if folder == ai_edited_root:
            for src in files:
                done += 1
                logger.info(
                    f"[{done}/{total}] skip (not inside a product-code folder): {src.name}"
                )
            continue
        code = norm_code(folder_name)
        allowed = products.get(code, [])
        allowed_names = {name for name, _ in allowed}

        if folder_name not in announced:
            announced.add(folder_name)
            if allowed:
                names = ", ".join(name for name, _ in allowed)
                logger.info(f"colors for {folder_name} (from product list): {names}")
            else:
                reason = (
                    "color list is empty"
                    if code in products
                    else "code not found in database"
                )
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
                continue
            items.append(
                {
                    "src": src,
                    "parsed": parsed,
                    "rgb": None,
                    "detected": "",
                    "hexcode": "",
                    "assigned": None,
                    "error": "",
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

        for item in items:
            src = item["src"]
            done += 1
            key = source_key(src, config)
            if item["error"]:
                logger.error(f"[{done}/{total}] ERROR {key}: {item['error']}")
                failed.append((folder_name, src.name, item["error"]))
                continue

            parsed = item["parsed"]
            detected = item["detected"]
            hexcode = item["hexcode"]
            if parsed.color_english:
                color_name = parsed.color_english
                internal = canonical_color(slug(color_name), config)
                token = color_filename_token(color_name)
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
                token = auto_tokens.get(color_name, color_name.replace("-", "_"))
                origin = "product list"
                matched = True
                distance = None
                uncertain = False
            else:
                assigned = item["assigned"]
                color_name = assigned or detected
                internal = color_name
                token = auto_tokens.get(color_name, color_name.replace("-", "_"))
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
                        f"detected {detected} -> {color_name}"
                        + (f"  [check: distance {distance:.1f}]" if uncertain else "")
                    )

            view = parsed.view
            base = build_standard_stem(folder_name, token, view)
            stem = base
            seq = 2
            while _name_taken(stem, folder_name, existing_stems, config):
                stem = build_standard_stem(folder_name, token, view, seq)
                seq += 1
            dest = output_root / folder_name / f"{stem}.webp"
            try:
                _convert_to_webp(src, dest, config)
            except Exception as exc:
                message = f"could not convert image: {exc}"
                logger.error(f"[{done}/{total}] ERROR {key}: {message}")
                failed.append((folder_name, src.name, message))
                continue

            manifest[key] = {
                "output": dest.relative_to(output_root).as_posix(),
                "code": folder_name,
                "color": color_name,
                "detected": detected,
                "hex": hexcode,
                "featured": view == "Main",
                "view": view,
                "color_source": origin,
                "matched": matched,
                "distance": None if distance is None else round(distance, 2),
                "uncertain": uncertain,
                "allowed": ", ".join(name for name, _ in allowed),
            }
            existing_stems.add(stem)
            save_manifest(manifest, config)  # save progress after every image
            logger.info(
                f"[{done}/{total} {done / total * 100:.0f}%] {key} -> "
                f"{output_root.name}/{dest.relative_to(output_root)}"
            )

    save_manifest(manifest, config)
    missing = missing + no_colors + failed
    records = manifest_records(manifest)
    write_color_report(records, missing, config)
    logger.info(
        f"color report: {config.color_report_path.name} "
        f"({len(records)} image(s), {len(missing)} problem(s))"
    )
    logger.info("[100%] process: all images done.")
