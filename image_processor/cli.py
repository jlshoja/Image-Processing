"""Command-line interface for the image processing application."""
from __future__ import annotations

import logging
import sys
from typing import Sequence

from .config import Config
from .converter import convert, find_sources
from .logging_setup import configure_logging
from .processor import find_photoroom_sources, process

logger = logging.getLogger(__name__)


def _print_usage(config: Config) -> None:
    max_kb = config.encoding["max_bytes"] // 1024
    logger.info("Usage: python process_images.py [convert|process]")
    logger.info(f"  settings: {config.settings_file}")
    logger.info(
        f"  convert - option 1: convert all images from '{config.source_dir}' "
        f"to WebP under {max_kb} KB, keeping names/folders -> '{config.converted_dir}'"
    )
    logger.info(
        f"  process - option 2: read '{config.photoroom_dir}', name every image by "
        f"its color (matched with the product database) and save to "
        f"'{config.output_dir}/<product code>/'"
    )
    logger.info(
        f"  outputs: report '{config.color_report_path}', "
        f"manifest '{config.manifest_path}'"
    )


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = list(sys.argv[1:] if argv is None else argv)
    mode = args[0].lower() if args else ""
    config = Config.load()
    if mode not in ("convert", "process"):
        _print_usage(config)
        return 0
    logger.info(f"settings: {config.settings_file}")
    if mode == "convert":
        converted = convert(find_sources(config), config)
        logger.info(
            f"\n{len(converted)} file(s) ensured as webp in {config.converted_dir.name}/."
        )
    else:
        process(find_photoroom_sources(config), config)
        logger.info(f"\nDone: outputs in {config.output_dir}/<product code>/.")
    return 0
