"""WebP conversion stages: upload preparation for AI and final site output."""
from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

from .config import Config, ensure_separate_output

logger = logging.getLogger(__name__)
LANCZOS = Image.Resampling.LANCZOS


def prepare(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img)  # phone photos: apply the rotation flag
    if img.mode in ("RGBA", "LA", "PA", "P"):
        img = img.convert("RGBA")
        white = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(white, img)
    return img.convert("RGB")


def compress(
    img: Image.Image,
    dest: Path,
    config: Config,
    max_bytes: int | None = None,
    allow_blur: bool = True,
) -> int:
    """Save img as WebP at dest, as small as needed to fit max_bytes.

    The file left on disk is always the one for the returned quality.
    """
    encoding = config.encoding
    if max_bytes is None:
        max_bytes = encoding["max_bytes"]
    quality_start = encoding["quality_start"]
    quality_floor = encoding["quality_floor"]
    webp_method = encoding["method"]
    blur_radii = encoding["blur_radii"]

    def encode_at(im: Image.Image, quality: int) -> int:
        im.save(dest, format="WEBP", quality=quality, method=webp_method)
        return dest.stat().st_size

    # one save is enough in the common case: start quality already fits
    if encode_at(img, quality_start) <= max_bytes:
        return quality_start

    def search(im: Image.Image) -> int | None:
        lo, hi = quality_floor, quality_start - 1
        best, last = None, None
        while lo <= hi:
            mid = (lo + hi) // 2
            last = mid
            if encode_at(im, mid) <= max_bytes:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if best is not None and best != last:
            encode_at(im, best)  # the last probe may have been a larger file
        return best

    quality = search(img)
    if quality is not None:
        return quality
    last_im = img
    if allow_blur:
        for radius in blur_radii:
            last_im = img.filter(ImageFilter.GaussianBlur(radius))
            quality = search(last_im)
            if quality is not None:
                return quality
    size = encode_at(last_im, quality_floor)
    logger.warning(
        f"    warning: {dest.name} is still {size / 1024:.1f} KB "
        f"(limit {max_bytes / 1024:.0f} KB) at quality {quality_floor}"
    )
    return quality_floor


def convert_file(src: Path, dest: Path, config: Config) -> tuple[int, str, float]:
    encoding = config.encoding
    started = time.perf_counter()
    if src.suffix.lower() == ".webp" and src.stat().st_size <= encoding["max_bytes"]:
        shutil.copyfile(src, dest)
        return encoding["quality_start"], "copied", time.perf_counter() - started
    with Image.open(src) as raw:
        img = prepare(raw)
    max_side = encoding["convert_max_side"]
    if max_side and max(img.size) > max_side:
        img.thumbnail((max_side, max_side), LANCZOS)
    quality = compress(img, dest, config, encoding["max_bytes"])
    return quality, "compressed", time.perf_counter() - started


def _supported_extensions(config: Config) -> set[str]:
    return {ext.lower() for ext in config.files["supported_extensions"]}


def _find_images(root: Path, config: Config, excluded_names: set[str]) -> list[Path]:
    supported = _supported_extensions(config)
    return [
        p
        for p in sorted(root.rglob("*"))
        if p.is_file()
        and p.suffix.lower() in supported
        and not set(p.relative_to(root).parts).intersection(excluded_names)
    ]


def find_sources(config: Config) -> list[Path]:
    """Original photos to compress for uploading to the AI editor."""
    excluded = {config.converted_dir.name, config.output_dir.name, config.final_dir.name}
    return _find_images(config.source_dir, config, excluded)


def find_processed_sources(config: Config) -> list[Path]:
    """Color-named processed images to convert into final site-ready WebP files."""
    return _find_images(config.output_dir, config, set())


def _convert_tree(
    sources: list[Path],
    source_root: Path,
    target_root: Path,
    config: Config,
    action: str,
) -> list[Path]:
    converted = []
    planned: dict[Path, Path] = {}
    total = len(sources)
    target_root.mkdir(parents=True, exist_ok=True)
    logger.info(f"found {total} source file(s) in {source_root}  ->  {target_root}")
    for i, src in enumerate(sources, 1):
        pct = i / total * 100 if total else 100
        rel = src.relative_to(source_root)
        dest = (target_root / rel.parent / f"{src.stem}.webp").resolve()
        if dest in planned and planned[dest] != src:
            # a.jpg and a.png in one folder would both become a.webp
            alt = dest.with_name(f"{src.stem}_{src.suffix.lstrip('.').lower()}.webp")
            logger.warning(f"    warning: {rel} would overwrite {planned[dest].name}, using {alt.name}")
            dest = alt
        planned[dest] = src
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            converted.append(dest)
            continue
        # write to a temp file so an interrupted run never leaves a broken .webp
        tmp = dest.with_name(f"{dest.stem}.part.webp")
        try:
            quality, mode, seconds = convert_file(src, tmp, config)
            tmp.replace(dest)
        finally:
            if tmp.exists():
                tmp.unlink()
        converted.append(dest)
        kb = dest.stat().st_size / 1024
        logger.info(
            f"[{i}/{total} {pct:.0f}%] {action}: {rel} -> "
            f"{target_root.name}/{dest.relative_to(target_root)}  {kb:.1f} KB  "
            f"q={quality}  {mode}  {seconds:.1f} s"
        )
    logger.info(f"[100%] {action}: {total} file(s) checked.\n")
    return converted


def convert(sources: list[Path], config: Config) -> list[Path]:
    """Stage 1: convert original photos to WebP under 100 KB for AI upload."""
    ensure_separate_output(config.source_dir, config.converted_dir, "source originals", "converted output")
    return _convert_tree(sources, config.source_dir, config.converted_dir, config, "convert")


def finalize(config: Config, sources: list[Path] | None = None) -> list[Path]:
    """Stage 3: convert processed images to final WebP under 100 KB for the site."""
    ensure_separate_output(config.output_dir, config.final_dir, "processed images", "site-ready output")
    if sources is None:
        sources = find_processed_sources(config)
    return _convert_tree(sources, config.output_dir, config.final_dir, config, "finalize")
