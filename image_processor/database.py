"""Product database and color-mapping Excel readers."""
from __future__ import annotations

import logging
import re
from pathlib import Path

import openpyxl

from .color_naming import canonical_color, color_ref
from .config import Config
from .text import norm_code, norm_text, slug, strip_count

logger = logging.getLogger(__name__)


def _norm_name(text: str) -> str:
    return re.sub(r"[\s_\-]+", "", text).casefold()


def locate_file(
    path: Path, allow_fuzzy_match: bool = False
) -> tuple[Path | None, list[Path]]:
    """Find an input workbook by its exact configured path.

    Fuzzy name matching (small differences in the file name) runs only when
    ``allow_fuzzy_match`` is explicitly true. Returns (found file or None,
    Excel files in the same folder).
    """
    if path.is_file():
        return path, []
    folder = path.parent
    if not folder.is_dir():
        return None, []
    candidates = [
        p for p in sorted(folder.glob("*.xls*")) if not p.name.startswith("~$")
    ]
    if not allow_fuzzy_match:
        return None, candidates
    want = _norm_name(path.stem)
    exact = [p for p in candidates if _norm_name(p.stem) == want]
    if len(exact) == 1:
        return exact[0], candidates
    close = [p for p in candidates if _norm_name(p.stem).startswith(want)]
    if len(close) == 1:
        return close[0], candidates
    return None, candidates


def require_inputs(config: Config) -> Config:
    """Stop before touching any image if the database or color map is missing."""
    for label, key in (("product database", "product_db"), ("color mapping", "color_map")):
        path = config.path(key)
        found, candidates = locate_file(path, config.allow_fuzzy_match)
        if found is None:
            lines = [
                "خطا: فایل اکسل پیدا نشد؛ هیچ عکسی پردازش نشد. مسیر فایل "
                "را در تنظیمات درست کنید و دوباره اجرا کنید.",
                f"{label} not found: {path}",
            ]
            if candidates:
                lines.append("Excel files in that folder:")
                lines += [f"  {p.name}" for p in candidates]
            lines.append(
                "Fix the path in settings.local.json and run again. Nothing was processed."
            )
            raise SystemExit("\n".join(lines))
        if found != path:
            logger.warning(
                f"warning: {label}: fuzzy match (paths.allow_fuzzy_match=true): "
                f"using '{found.name}' (configured: '{path.name}')"
            )
            config = config.with_paths(**{key: str(found)})
    return config


def _sheet(workbook, cfg: dict):
    name = cfg.get("sheet")
    if name in (None, ""):
        return workbook[workbook.sheetnames[0]]
    if name in workbook.sheetnames:
        return workbook[name]
    if len(workbook.sheetnames) == 1:
        # Minimal workbook: the named sheet is absent but there is only
        # one sheet to read, so a missing optional sheet name is no error.
        logger.warning(
            f"warning: sheet {name!r} not found; using the only sheet "
            f"{workbook.sheetnames[0]!r}"
        )
        return workbook[workbook.sheetnames[0]]
    raise SystemExit(
        "خطا: شیت خواسته‌شده در فایل اکسل پیدا نشد؛ هیچ عکسی پردازش "
        f"نشد. نام شیت را درست کنید و دوباره اجرا کنید. "
        f"(sheet {name!r} not found; sheets: {', '.join(workbook.sheetnames)})"
    )


def _cfg_int(cfg: dict, key: str, default: int) -> int:
    """Optional integer config key (header row / fallback column)."""
    try:
        value = int(cfg.get(key) or default)
    except (TypeError, ValueError):
        return default
    return value if value >= 1 else default


def _column_index(header_values, target: str | None, fallback: int) -> int:
    """Header-first column lookup; 1-based ``fallback`` only if header absent."""
    if target:
        wanted = norm_text(target)
        for i, value in enumerate(header_values or ()):
            if value and norm_text(value) == wanted:
                return i
        logger.warning(
            f"warning: header {target!r} not found in workbook header row; "
            f"using fallback column {fallback}"
        )
    return fallback - 1


def load_color_map(config: Config) -> dict[str, str]:
    color_map_path = config.color_map_path
    cfg = config.color_map
    if not color_map_path.exists():
        logger.warning(f"warning: color mapping file not found: {color_map_path}")
        return {}
    wb = openpyxl.load_workbook(color_map_path, read_only=True, data_only=True)
    try:
        ws = _sheet(wb, cfg)
        header_row = _cfg_int(cfg, "header_row", 1)
        header = list(
            ws.iter_rows(min_row=header_row, max_row=header_row, values_only=True)
        )
        persian_col = _column_index(
            header[0] if header else (),
            cfg.get("persian_header"),
            _cfg_int(cfg, "persian_column", 1),
        )
        english_col = _column_index(
            header[0] if header else (),
            cfg.get("english_header"),
            _cfg_int(cfg, "english_column", 2),
        )
        mapping = {}
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            persian = row[persian_col] if len(row) > persian_col else None
            english = row[english_col] if len(row) > english_col else None
            if persian and english:
                mapping.setdefault(norm_text(persian), slug(english))
        return mapping
    finally:
        wb.close()


def load_color_entries(config: Config) -> list[tuple[str, str]]:
    """Original (Persian, English) mapping pairs for filename label lookup.

    Unlike :func:`load_color_map`, this keeps the mapping's displayed English
    names untouched (no slugification) and performs no spelling normalization.
    The ``Color code`` column is intentionally not used for filenames.
    """
    color_map_path = config.color_map_path
    cfg = config.color_map
    if not color_map_path.exists():
        logger.warning(f"warning: color mapping file not found: {color_map_path}")
        return []
    wb = openpyxl.load_workbook(color_map_path, read_only=True, data_only=True)
    try:
        ws = _sheet(wb, cfg)
        header_row = _cfg_int(cfg, "header_row", 1)
        header = list(
            ws.iter_rows(min_row=header_row, max_row=header_row, values_only=True)
        )
        persian_col = _column_index(
            header[0] if header else (),
            cfg.get("persian_header"),
            _cfg_int(cfg, "persian_column", 1),
        )
        english_col = _column_index(
            header[0] if header else (),
            cfg.get("english_header"),
            _cfg_int(cfg, "english_column", 2),
        )
        entries: list[tuple[str, str]] = []
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            persian = row[persian_col] if len(row) > persian_col else None
            english = row[english_col] if len(row) > english_col else None
            if persian not in (None, "") and english not in (None, ""):
                entries.append((str(persian).strip(), str(english).strip()))
        return entries
    finally:
        wb.close()


def resolve_color(raw, color_map: dict[str, str]) -> str | None:
    text = norm_text(raw)
    if not text:
        return None
    tries = [text]
    stripped = norm_text(strip_count(raw))
    if stripped and stripped != text:
        tries.append(stripped)
    variants = []
    for t in tries:
        variants.append(t)
        words = t.split()
        if words and len(words[-1]) > 2 and words[-1].endswith("ی"):
            variants.append(" ".join(words[:-1] + [words[-1][:-1]]))
        if t.endswith("سورمه"):
            variants.append(t + " ای")
        if "سورمه" in t:
            variants.append(t.replace("سورمه", "سرمه"))
        if t.endswith("نسکافه"):
            variants.append(t + " ای")
    for v in variants:
        if v in color_map:
            return color_map[v]
    # fallback: longest mapped color name that appears as whole word(s) in the text
    padded = f" {text} "
    best = None
    for key, english in color_map.items():
        if key and f" {key} " in padded and (best is None or len(key) > len(best[0])):
            best = (key, english)
    return best[1] if best else None


def product_rows(config: Config):
    product_db = config.product_db_path
    cfg = config.database
    if not product_db.exists():
        logger.warning(f"warning: product database not found: {product_db}")
        return
    wb = openpyxl.load_workbook(product_db, read_only=True, data_only=True)
    try:
        ws = _sheet(wb, cfg)
        header_row = _cfg_int(cfg, "header_row", 1)
        header = list(
            ws.iter_rows(min_row=header_row, max_row=header_row, values_only=True)
        )
        code_col = _column_index(
            header[0] if header else (),
            cfg.get("code_header"),
            _cfg_int(cfg, "code_column", 1),
        )
        color_col = _column_index(
            header[0] if header else (),
            cfg.get("color_header"),
            _cfg_int(cfg, "color_column", 14),
        )
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            code = row[code_col] if len(row) > code_col else None
            raw = row[color_col] if len(row) > color_col else None
            if code not in (None, ""):
                yield norm_code(code), "" if raw is None else str(raw)
    finally:
        wb.close()


def load_database(
    config: Config,
) -> tuple[dict[str, list[tuple[str, tuple | None]]], list[tuple[str, str, str]]]:
    """Read the product database and color mapping once.

    Returns (products, missing):
    - products: product code -> allowed colors (English), e.g. 'آبی ۱ | قرمز ۲'
      becomes [blue, red]. Codes with an empty color cell map to [].
    - missing: (code, color text, problem) for colors without a mapping entry.
    """
    color_map = load_color_map(config)
    products: dict[str, list[tuple[str, tuple | None]]] = {}
    missing: list[tuple[str, str, str]] = []
    seen = set()
    for code, raw in product_rows(config):
        allowed = products.setdefault(code, [])
        for segment in re.split(r"[|,،;؛\n]", raw):
            if not strip_count(segment).strip():
                continue  # empty, or just a count
            english = resolve_color(segment, color_map)
            if not english:
                key = (code, norm_text(segment))
                if key not in seen:
                    seen.add(key)
                    missing.append((code, segment.strip(), "no entry in color mapping"))
                continue
            english = canonical_color(english, config)
            if english not in {name for name, _ in allowed}:
                allowed.append((english, color_ref(english, config)))
    # In a multi-color product a color without a reference can never be chosen
    # by the nearest-color match, so tell the user to add it to color_refs.
    for code, allowed in products.items():
        if len(allowed) > 1:
            for name, ref in allowed:
                if ref is None:
                    missing.append(
                        (code, name, "no reference color: add it to color_refs in settings.json")
                    )
    return products, missing
