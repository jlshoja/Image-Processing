"""Command-line interface for the image processing application."""
from __future__ import annotations

import logging
import sys
from typing import Sequence

from .config import Config
from .converter import convert, finalize, find_sources
from .logging_setup import configure_logging
from .processor import find_ai_edited_sources, process

logger = logging.getLogger(__name__)


def _print_usage(config: Config) -> None:
    max_kb = config.encoding["max_bytes"] // 1024
    logger.info("Usage: python -m image_processor [convert|process|finalize]")
    logger.info(f"  settings: {config.settings_file}")
    logger.info(
        f"  convert  - stage 1: compress original photos to WebP under {max_kb} KB "
        f"for AI upload: '{config.source_dir}' -> '{config.converted_dir}'"
    )
    logger.info(
        f"  process  - stage 2: name AI-edited photos by product color "
        f"(matched with the product database): '{config.ai_edited_dir}/<product code>/' "
        f"-> '{config.output_dir}/<product code>/'"
    )
    logger.info(
        f"  finalize - stage 3: convert processed photos to WebP under {max_kb} KB "
        f"for the website: '{config.output_dir}' -> '{config.final_dir}'"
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
    if mode not in ("convert", "process", "finalize"):
        _print_usage(config)
        return 0
    logger.info(f"settings: {config.settings_file}")
    if mode == "convert":
        converted = convert(find_sources(config), config)
        logger.info(
            f"\n{len(converted)} file(s) prepared for AI upload in {config.converted_dir}/."
        )
    elif mode == "process":
        process(find_ai_edited_sources(config), config)
        logger.info(f"\nDone: outputs in {config.output_dir}/<product code>/.")
    else:
        ready = finalize(config)
        logger.info(
            f"\n{len(ready)} file(s) ready for website upload in {config.final_dir}/."
        )
    return 0
