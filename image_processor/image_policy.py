"""``main-gallery-count-v1`` count policy (contract 1.1.1, D-006/D-007).

Pure helpers: compute a product's effective layout as the union, by canonical
site-ready relative output path (POSIX), of existing output files, existing
manifest records and this run's planned outputs. Each path counts once.
Exactly one ``Main`` and zero or one ``Gallery_01`` are allowed; a missing
``Gallery_01`` never holds. No file is ever selected, deleted or renamed here.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import PurePosixPath

_ROLE_RE = re.compile(r"_(Main|Gallery_01)(?:_\d+)?$")


@dataclass(frozen=True)
class LayoutVerdict:
    main_count: int
    gallery_count: int
    reason_code: str = ""  # "", MISSING_MAIN, MULTIPLE_MAIN, MULTIPLE_GALLERY_01

    @property
    def held(self) -> bool:
        return bool(self.reason_code)

    def held_problem(self, sku: str) -> str:
        """Exact ``missing``-sheet problem text for a held product."""
        if self.reason_code == "MISSING_MAIN":
            fix = f"add exactly one Main photo for {sku}"
        elif self.reason_code == "MULTIPLE_MAIN":
            fix = (
                f"keep exactly one Main photo for {sku} "
                "and correct the others manually"
            )
        elif self.reason_code == "MULTIPLE_GALLERY_01":
            fix = (
                f"keep at most one Gallery_01 photo for {sku} "
                "and correct the extra files manually"
            )
        else:  # pragma: no cover - only called for held verdicts
            fix = f"check the photos for {sku}"
        return (
            f"held: {self.reason_code} "
            f"({self.main_count} Main / {self.gallery_count} Gallery_01); "
            f"fix: {fix}; existing files are not changed"
        )


def role_from_output(output: str, view: str = "") -> str:
    """``Main``/``Gallery_01`` role of an output path (filename grammar first)."""
    stem = PurePosixPath(str(output).replace("\\", "/")).stem
    match = _ROLE_RE.search(stem)
    if match:
        return match.group(1)
    return view if view in ("Main", "Gallery_01") else ""


def effective_layout(
    existing_files,
    manifest_outputs,
    planned_outputs,
) -> dict[str, str]:
    """Union by canonical relative output path -> role (each path once).

    ``manifest_outputs`` / ``planned_outputs`` are ``(output, view)`` pairs;
    ``existing_files`` are output paths. A planned view wins for its path,
    then the manifest view, then the filename grammar.
    """
    layout: dict[str, str] = {}
    for output in existing_files:
        key = str(output).replace("\\", "/")
        layout[key] = role_from_output(key)
    for output, view in manifest_outputs:
        key = str(output).replace("\\", "/")
        layout[key] = role_from_output(key, view)
    for output, view in planned_outputs:
        key = str(output).replace("\\", "/")
        layout[key] = view if view in ("Main", "Gallery_01") else role_from_output(key, view)
    return layout


def count_verdict(layout: dict[str, str]) -> LayoutVerdict:
    main = sum(1 for role in layout.values() if role == "Main")
    gallery = sum(1 for role in layout.values() if role == "Gallery_01")
    if main == 0:
        reason = "MISSING_MAIN"
    elif main > 1:
        reason = "MULTIPLE_MAIN"
    elif gallery > 1:
        reason = "MULTIPLE_GALLERY_01"
    else:
        reason = ""
    return LayoutVerdict(main_count=main, gallery_count=gallery, reason_code=reason)


__all__ = ["LayoutVerdict", "count_verdict", "effective_layout", "role_from_output"]
