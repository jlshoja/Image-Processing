"""Color space conversion and perceptual distance calculations."""
from __future__ import annotations

import numpy as np

from .config import Config


def hex_to_rgb(value: str) -> tuple[float, float, float]:
    text = str(value).strip().lstrip("#")
    return (
        int(text[0:2], 16),
        int(text[2:4], 16),
        int(text[4:6], 16),
    )


def rgb_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(round(c)))) for c in rgb))


def rgb_to_hsv(rgb) -> tuple[float, float, float]:
    r, g, b = (float(c) / 255.0 for c in rgb)
    mx, mn = max(r, g, b), min(r, g, b)
    delta = mx - mn
    if delta == 0:
        hue = 0.0
    elif mx == r:
        hue = (60 * ((g - b) / delta)) % 360
    elif mx == g:
        hue = 60 * ((b - r) / delta) + 120
    else:
        hue = 60 * ((r - g) / delta) + 240
    sat = 0.0 if mx == 0 else delta / mx
    return float(hue), float(sat), float(mx)


def rgb_to_lab(rgb: tuple[float, float, float], color_space: dict) -> np.ndarray:
    c = np.array(rgb, dtype=np.float32) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array(color_space["rgb_to_xyz"], dtype=np.float32)
    xyz = m @ c / np.array(color_space["white_point"], dtype=np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array(
        [116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])], dtype=np.float32
    )


def lab_chroma_hue(lab: np.ndarray) -> tuple[float, float, float]:
    a, b = float(lab[1]), float(lab[2])
    return float(lab[0]), float(np.hypot(a, b)), float(np.degrees(np.arctan2(b, a)) % 360)


def hue_diff(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360
    return min(d, 360 - d)


def color_distance(
    rgb: tuple[float, float, float],
    ref: tuple[float, float, float] | list[tuple[float, float, float]],
    config: Config,
) -> float:
    """Distance between an object colour and a reference colour (or shades).

    Neutral products (white, cream, gray, black) are compared by lightness and
    Lab chroma: a white bag is a light neutral, not a "yellow" one. Coloured
    products are compared by hue first, plus weighted lightness and saturation,
    so a muted sage-green bag is not pulled to a dark brown reference just
    because it is dark. Neutral references get a hue penalty for saturated
    objects, so a navy bag is never matched to black.
    """
    if isinstance(ref, list):
        return min((color_distance(rgb, shade, config) for shade in ref), default=float("inf"))

    matching = config.color_matching
    neutral_chroma = matching.get("neutral_chroma", 3.0)
    neutral_sat = matching.get("neutral_saturation", 0.1)
    neutral_ref_sat = matching.get("neutral_ref_saturation", 0.15)
    lightness_weight = matching.get("lightness_weight", 0.5)
    hue_weight = matching.get("hue_weight", 0.4)
    saturation_weight = matching.get("saturation_weight", 0.1)
    neutral_mismatch = matching.get("neutral_mismatch_penalty", 6.0)
    max_hue_penalty = matching.get("max_hue_penalty", 90.0)

    lab = rgb_to_lab(rgb, config.color_space)
    L, C, _ = lab_chroma_hue(lab)
    ref_lab = rgb_to_lab(ref, config.color_space)
    ref_L, ref_C, _ = lab_chroma_hue(ref_lab)
    h, s, _ = rgb_to_hsv(rgb)
    ref_h, ref_s, _ = rgb_to_hsv(ref)

    if s < neutral_sat or C < neutral_chroma:
        base = float(np.hypot(0.5 * (L - ref_L), 0.8 * (C - ref_C)))
        # a gray/white/black bag never *is* a tinted colour: when a neutral
        # reference is available it must win over cream/honey/green references.
        if ref_s >= neutral_sat and ref_C >= neutral_chroma:
            base = float(np.hypot(base, neutral_mismatch))
        return base
    if ref_s < neutral_sat or ref_C < neutral_chroma:
        hue_deg = max_hue_penalty * min(1.0, s / neutral_ref_sat)
    else:
        hue_deg = hue_diff(h, ref_h)
    return float(
        np.sqrt(
            (lightness_weight * (L - ref_L)) ** 2
            + (hue_weight * hue_deg) ** 2
            + (saturation_weight * abs(s - ref_s) * 100) ** 2
        )
    )


def identity_distance(
    rgb1: tuple[float, float, float],
    rgb2: tuple[float, float, float],
    config: Config,
) -> float:
    """Whether two photos show the same bag colour.

    Hue and saturation identify a colour; lightness only counts a little because
    shadows and lighting change it between shots of one bag. A neutral bag (white,
    gray, black) is never the same bag as a clearly saturated one.
    """
    matching = config.color_matching
    hue_weight = matching.get("identity_hue_weight", 0.5)
    sat_weight = matching.get("identity_saturation_weight", 0.4)
    lightness_weight = matching.get("identity_lightness_weight", 0.3)
    neutral_sat = matching.get("neutral_saturation", 0.1)

    L1 = rgb_to_lab(rgb1, config.color_space)[0]
    L2 = rgb_to_lab(rgb2, config.color_space)[0]
    h1, s1, _ = rgb_to_hsv(rgb1)
    h2, s2, _ = rgb_to_hsv(rgb2)
    neutral1, neutral2 = s1 < neutral_sat, s2 < neutral_sat
    if neutral1 and neutral2:
        return float(np.hypot(0.3 * (L1 - L2), 0.6 * abs(s1 - s2) * 100))
    if neutral1 or neutral2:
        return 100.0
    return float(
        np.sqrt(
            (lightness_weight * (L1 - L2)) ** 2
            + (hue_weight * hue_diff(h1, h2)) ** 2
            + (sat_weight * abs(s1 - s2) * 100) ** 2
        )
    )
