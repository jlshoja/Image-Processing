"""Persian product filename labels and standardized English filename tokens.

Filename standard: ``ProductCode_Color_ImageType.webp`` or
``ProductCode_Color.webp`` when no view label is present.

Color names come from ``color_mapping.xlsx`` (English column) with spacing
(ZWNJ / spaces) treated as equivalent.  Other spelling differences are not
merged silently: if a filename contains Persian text that does not match the
view-label table or a color-mapping entry, parsing returns a ``problem`` so the
caller can report it and ask the user.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# Persian/Arabic letter ranges used for word-boundary checks.
_LETTERS = "\u0621-\u063A\u0641-\u064A\u066E-\u06D3\u06D5\u06E5\u06E6\u06EE\u06EF\u06FA-\u06FC\u06FF"
_SPACE = r"[\s\u200c\u200d\u200e\u200f]"
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

# English names in the mapping that need a filename-friendly form (agreed with
# the user).  The mapping workbook itself is never modified.
COLOR_NAME_OVERRIDES = {
    "Café au Lait (Nescafé)": "Nescafe",
    "Dark Café au Lait (Nescafé)": "Dark_Nescafe",
}

# View labels (Persian and English digits are equivalent; spacing before a
# number is optional).  Order matters: longer / numbered labels first.
_VIEW_PATTERNS: list[tuple[re.Pattern, str]] = []


def _view_pattern(body: str) -> re.Pattern:
    return re.compile(f"(?<![{_LETTERS}]){body}(?![{_LETTERS}])")


for _body, _identifier in [
    (r"(?:نمای\s*)?بالا\s*1", "Top_01"),
    (r"(?:نمای\s*)?بالا\s*2", "Top_02"),
    (r"شاخص\s*1", "Main"),
    (r"شاخص\s*2", "Gallery_01"),
    (r"(?:نمای\s*)?بالا(?![0-9])", "Top"),
    (r"(?:نمای\s*)?جلو", "Front"),
    (r"(?:نمای\s*)?بغل", "Side"),
    (r"(?:نمای\s*)?جانبی", "Side"),
    (r"(?:نمای\s*)?پشت", "Back"),
]:
    _VIEW_PATTERNS.append((_view_pattern(_body), _identifier))


@dataclass
class ParsedFilename:
    color_persian: str = ""
    color_english: str = ""
    view: str = ""
    problem: str = ""


@dataclass
class _ColorPattern:
    pattern: re.Pattern
    persian: str
    english: str


def normalize_spacing(value: str) -> str:
    """Normalize only spacing (spaces, ZWNJ, direction marks) and digits."""
    s = str(value).translate(_DIGITS)
    s = re.sub(r"[\u200c\u200d\u200e\u200f]", " ", s)
    s = re.sub(r"[\-_–—]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def compile_color_patterns(entries: list[tuple[str, str]]) -> list[_ColorPattern]:
    """Compile mapping entries into spacing-tolerant whole-word patterns."""
    compiled = []
    for persian, english in entries:
        if not persian or not english:
            continue
        words = [w for w in re.split(_SPACE + "+", str(persian).strip()) if w]
        if not words:
            continue
        body = f"{_SPACE}*".join(re.escape(w) for w in words)
        pattern = re.compile(f"(?<![{_LETTERS}]){body}(?![{_LETTERS}])")
        compiled.append(
            _ColorPattern(pattern, str(persian).strip(), str(english).strip())
        )
    return compiled


def find_color_in_filename(stem: str, entries: list[_ColorPattern]):
    """Return the longest mapping color found in ``stem``.

    Returns ``(match, problem)`` where ``match`` is the ``re.Match`` or None.
    ``problem`` is non-empty when two different colors of the same length match.
    """
    matches = []
    for entry in entries:
        m = entry.pattern.search(stem)
        if m:
            length = len(re.sub(r"\s+", "", m.group(0)))
            matches.append((length, m, entry))
    if not matches:
        return None, ""
    matches.sort(key=lambda item: -item[0])
    best_length = matches[0][0]
    best = [item for item in matches if item[0] == best_length]
    names = {item[2].english for item in best}
    if len(names) > 1:
        return None, "ambiguous color label"
    return best[0][1], ""


def parse_view_label(text: str) -> tuple[str, str]:
    """Extract a standardized image-view identifier from the remaining text.

    Returns ``(view, problem)``; ``view`` is empty when no view label exists.
    """
    s = normalize_spacing(text)
    found: list[str] = []
    remaining = s
    for pattern, identifier in _VIEW_PATTERNS:
        m = pattern.search(remaining)
        if not m:
            continue
        found.append(identifier)
        remaining = (remaining[: m.start()] + " " + remaining[m.end() :]).strip()
        remaining = re.sub(r"\s+", " ", remaining)
        if len(set(found)) > 1:
            return "", "multiple image-view labels in filename"
    leftover = re.sub(r"[^" + _LETTERS + r"]+", " ", remaining).strip()
    if leftover:
        return "", f"unrecognized Persian label: {leftover}"
    return (found[0] if found else ""), ""


def parse_filename(stem: str, entries: list[_ColorPattern]) -> ParsedFilename:
    match, problem = find_color_in_filename(stem, entries)
    if problem:
        return ParsedFilename(problem=problem)
    view_text = stem
    parsed = ParsedFilename()
    if match is not None:
        entry = next(e for e in entries if e.pattern is match.re)
        parsed.color_persian = entry.persian
        parsed.color_english = entry.english
        view_text = (stem[: match.start()] + " " + stem[match.end() :]).strip()
    view, view_problem = parse_view_label(view_text)
    if view_problem:
        return ParsedFilename(problem=view_problem)
    parsed.view = view
    return parsed


def _override_key(name: str) -> str:
    """Space/underscore-insensitive lookup key for override labels."""
    return re.sub(r"[\s_]+", " ", str(name).strip()).casefold()


def color_filename_token(english: str, overrides: dict | None = None) -> str:
    """Mapping English name -> filename color token.

    ``overrides`` (from ``files.color_name_overrides``) are merged over the
    built-in defaults, so old settings files without the key keep the exact
    legacy Nescafe tokens and a custom entry can add or replace a label.
    Lookup tolerates spaced/underscored spellings of a label.
    """
    name = str(english).strip()
    table = dict(COLOR_NAME_OVERRIDES)
    if overrides:
        table.update({str(k): str(v) for k, v in overrides.items()})
    if name in table:
        return table[name]
    key = _override_key(name)
    for label, token in table.items():
        if _override_key(label) == key:
            return token
    return re.sub(r"\s+", "_", name)


def build_standard_stem(
    product_code: str, color_token: str, view: str = "", seq: int = 1
) -> str:
    """Build ``ProductCode_Color[_ImageType][_NN]`` stem (without extension)."""
    parts = [str(product_code), str(color_token)]
    if view:
        parts.append(str(view))
    stem = "_".join(part for part in parts if part)
    if seq > 1:
        stem = f"{stem}_{seq:02d}"
    return stem


__all__ = [
    "COLOR_NAME_OVERRIDES",
    "ParsedFilename",
    "build_standard_stem",
    "color_filename_token",
    "compile_color_patterns",
    "find_color_in_filename",
    "normalize_spacing",
    "parse_filename",
    "parse_view_label",
]
