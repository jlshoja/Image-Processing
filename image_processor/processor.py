"""Process workflow: name Photoroom product photos by their product color."""
from __future__ import annotations

import logging
import re
import shutil
from pathlib import Path

from .color_detection import detect_color, load_for_color, object_rgb
from .color_math import color_distance, rgb_hex
from .color_naming import assign_colors
from .config import Config, ensure_separate_output
from .database import load_database, require_inputs
from .manifest import load_manifest, manifest_records, save_manifest, source_key
from .report import write_color_report
from .text import is_featured, norm_code

logger = logging.getLogger(__name__)


def find_photoroom_sources(config: Config) -> list[Path]:
    photoroom_root = config.photoroom_dir
    if not photoroom_root.exists():
        raise SystemExit(f"photoroom folder not found: {photoroom_root}")
    supported = {ext.lower() for ext in config.files["supported_extensions"]}
    return [
        p
        for p in sorted(photoroom_root.rglob("*"))
        if p.is_file() and p.suffix.lower() in supported
    ]


def _glob_escape(text: str) -> str:
    return re.sub(r"([\[\]*?])", r"[\1]", text)


def _name_taken(out: str, folder: str, existing_stems: set[str], config: Config) -> bool:
    if out in existing_stems:
        return True
    target = config.output_dir / folder
    return target.exists() and any(target.glob(f"{_glob_escape(out)}.*"))


def process(sources: list[Path], config: Config) -> None:
    config = require_inputs(config)
    ensure_separate_output(config.photoroom_dir, config.output_dir, "photoroom input", "processed output")
    manifest = load_manifest(config)
    output_root = config.output_dir
    photoroom_root = config.photoroom_dir
    featured_keywords = config.files.get("featured_keywords", [])
    featured_suffix = config.files.get("featured_suffix", "main")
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
        f"found {len(sources)} image(s) in {photoroom_root.name}, "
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
        if folder == photoroom_root:
            for src in files:
                done += 1
                logger.info(
                    f"[{done}/{total}] skip (not inside a product-code folder): {src.name}"
                )
            continue
        code = norm_code(folder_name)
        allowed = products.get(code, [])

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

        if len(allowed) == 1:
            # single-color product: no detection needed
            entries = [(src, None, "single color", "") for src in files]
        else:
            entries = []
            for src in files:
                try:
                    img, alpha = load_for_color(src, config)
                    rgb = object_rgb(img, alpha, config)
                    entries.append(
                        (src, rgb, detect_color(img, alpha, config), rgb_hex(rgb))
                    )
                except Exception as exc:  # unreadable/corrupt image: report and go on
                    done += 1
                    logger.error(f"[{done}/{total}] ERROR {source_key(src, config)}: {exc}")
                    failed.append(
                        (folder_name, src.name, f"could not read image: {exc}")
                    )

        if len(allowed) == 1:
            colors = [allowed[0][0]] * len(entries)
        else:
            colors = assign_colors([entry[1] for entry in entries], allowed, config)

        for (src, rgb, detected, hexcode), assigned in zip(entries, colors):
            done += 1
            color = assigned or detected
            ref_by_name = {name: ref for name, ref in allowed}
            distance = (
                color_distance(rgb, ref_by_name[color], config)
                if rgb is not None and color in ref_by_name
                else None
            )
            uncertain = distance is not None and distance > assignment_penalty
            if rgb is not None:
                logger.info(
                    f"    color: rgb{tuple(int(round(c)) for c in rgb)} "
                    f"detected {detected} -> {color}"
                    + (f"  [check: distance {distance:.1f}]" if uncertain else "")
                )

            featured = is_featured(src, featured_keywords)
            seq = 1
            if featured:
                out = f"{folder_name}-{color}-{featured_suffix}"
                while _name_taken(out, folder_name, existing_stems, config):
                    out = f"{folder_name}-{color}-{featured_suffix}-{seq}"
                    seq += 1
            else:
                out = f"{folder_name}-{color}-{seq:02d}"
                while _name_taken(out, folder_name, existing_stems, config):
                    seq += 1
                    out = f"{folder_name}-{color}-{seq:02d}"

            dest = output_root / folder_name / f"{out}{src.suffix.lower()}"
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)  # no conversion: same file, new name

            key = source_key(src, config)
            manifest[key] = {
                "output": dest.relative_to(output_root).as_posix(),
                "code": folder_name,
                "color": color,
                "detected": detected,
                "hex": hexcode,
                "featured": featured,
                "matched": color in {name for name, _ in allowed},
                "distance": None if distance is None else round(distance, 2),
                "uncertain": uncertain,
                "allowed": ", ".join(name for name, _ in allowed),
            }
            existing_stems.add(dest.stem)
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
