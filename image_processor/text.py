"""Text normalization and filename helpers (Persian/Arabic aware)."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path
from typing import Iterable

_PERSIAN_VARIANTS = (
    ("ي", "ی"),
    ("ك", "ک"),
    ("ة", "ه"),
    ("أ", "ا"),
    ("إ", "ا"),
    ("آ", "ا"),
)
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def norm_text(text) -> str:
    s = str(text)
    for a, b in _PERSIAN_VARIANTS:
        s = s.replace(a, b)
    s = s.replace("\u200c", " ").replace("\u200f", " ").replace("\u200e", " ")
    s = s.replace("-", " ").replace("_", " ").replace("–", " ").replace("—", " ")
    s = re.sub(r"[\"'’]", "", s)
    return re.sub(r"\s+", " ", s).strip().casefold()


def norm_code(value) -> str:
    """Product code as used for matching folder names with database rows.

    Excel often returns integer codes as floats (1234.0) and users mix Persian
    and English digits, so both are normalised.
    """
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    s = str(value).translate(_DIGITS)
    s = re.sub(r"[\u200c\u200e\u200f]", "", s)
    return re.sub(r"\s+", "", s).upper()


def slug(text) -> str:
    s = unicodedata.normalize("NFKD", str(text))  # café -> cafe, not "caf"
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.strip().lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return re.sub(r"-+", "-", s).strip("-")


def strip_count(text: str) -> str:
    s = str(text).strip()
    s = re.sub(r"[\s\u200c]*[0-9۰-۹٠-٩]+$", "", s)
    return s.strip()


def is_featured(src: Path, keywords: Iterable[str]) -> bool:
    name = slug(src.stem)
    if not name:
        return False
    tokens = name.split("-")
    lowered = [keyword.lower() for keyword in keywords]
    return any(keyword in tokens for keyword in lowered)
