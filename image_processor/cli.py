"""Command-line interface for the image processing application."""
from __future__ import annotations

import logging
import sys
from typing import Sequence

from .config import Config
from .converter import convert, find_sources
from .logging_setup import configure_logging
from .processor import find_ai_edited_sources, process

logger = logging.getLogger(__name__)


def _print_usage(config: Config) -> None:
    max_kb = config.encoding["max_bytes"] // 1024
    logger.info("Usage: python -m image_processor [convert|process [--reprocess] [--profile <profile_id>]]")
    logger.info(f"  settings: {config.settings_file}")
    logger.info(
        f"  convert  - stage 1: compress original photos to WebP under {max_kb} KB "
        f"for AI upload: '{config.source_dir}' -> '{config.converted_dir}'"
    )
    logger.info(
        f"  process  - stage 2: recognize Persian filename labels, match colors and "
        f"write final WebP under {max_kb} KB: '{config.ai_edited_dir}/<product code>/' "
        f"-> '{config.final_dir}/<product code>/'"
    )
    logger.info(
        f"  outputs: report '{config.color_report_path}', "
        f"manifest '{config.manifest_path}'"
    )
    logger.info(
        f"  profile: {config.profile_id} "
        "(profiles/<profile_id>.json; default luxbaz_handbag)"
    )


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging()
    args = list(sys.argv[1:] if argv is None else argv)
    mode = args[0].lower() if args else ""
    extra = args[1:]
    reprocess = False
    profile_id = ""
    valid = mode in ("convert", "process")
    index = 0
    while valid and index < len(extra):
        flag = extra[index].lower()
        if flag == "--reprocess" and mode == "process" and not reprocess:
            reprocess = True
            index += 1
        elif flag == "--profile" and index + 1 < len(extra) and not profile_id:
            profile_id = extra[index + 1]
            index += 2
        else:
            valid = False
    config = Config.load()
    if profile_id:
        config = config.with_profile(profile_id)
    if not valid:
        _print_usage(config)
        return 0
    logger.info(f"settings: {config.settings_file}")
    logger.info(f"profile: {config.profile_id}")
    if mode == "convert":
        converted = convert(find_sources(config), config)
        logger.info(
            f"\n{len(converted)} file(s) prepared for AI upload in {config.converted_dir}/."
        )
    else:
        exit_code = process(
            find_ai_edited_sources(config), config, reprocess=reprocess
        )
        if exit_code:
            logger.warning(
                "\nنگه داشته شود: محصول‌های دارای ردیف held در شیت "
                "missing گزارش، قبل از ایمپورت ساخته نشوند؛ عکس را "
                "درست کنید و دوباره اجرا کنید. "
                f"(held product(s): see {config.color_report_path})"
            )
        else:
            logger.info(
                f"\nDone: website-ready WebP files in {config.final_dir}/<product code>/."
            )
        return exit_code
    return 0
