"""Detect the dominant product colour in an image."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from .color_math import rgb_to_hsv
from .config import Config

LANCZOS = Image.Resampling.LANCZOS


def load_for_color(path: Path, config: Config) -> tuple[Image.Image, np.ndarray | None]:
    """Load an image (downscaled) for color analysis.

    Returns an RGB image composited on white, plus a boolean mask of opaque
    pixels when the file has transparency (None otherwise).
    """
    detection = config.color_detection
    max_side = detection.get("max_side", 400)
    alpha_min = detection.get("alpha_threshold", 128)
    with Image.open(path) as raw:
        img = ImageOps.exif_transpose(raw)
    has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
    img = img.convert("RGBA" if has_alpha else "RGB")
    img.thumbnail((max_side, max_side), LANCZOS)
    if has_alpha:
        alpha = np.asarray(img.getchannel("A")) >= alpha_min
        white = Image.new("RGBA", img.size, (255, 255, 255, 255))
        return Image.alpha_composite(white, img).convert("RGB"), alpha
    return img, None


def background_rgb(rgb: np.ndarray) -> np.ndarray:
    """Background colour, estimated from a thin ring of the image border.

    Product photos are mostly a flat studio background around the object, so the
    median of the outer border is a solid estimate (and unlike "bright pixels are
    background" it does not erase white or cream products).
    """
    h, w, _ = rgb.shape
    r = max(1, int(min(h, w) * 0.03))
    edge = np.concatenate(
        [
            rgb[:r].reshape(-1, 3),
            rgb[-r:].reshape(-1, 3),
            rgb[:, :r].reshape(-1, 3),
            rgb[:, -r:].reshape(-1, 3),
        ]
    )
    return np.median(edge, axis=0)


def color_stats(img: Image.Image, alpha: np.ndarray | None, config: Config):
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    hsv = np.asarray(img.convert("HSV"), dtype=np.float32)
    h = hsv[..., 0] * 360.0 / 255.0
    s = hsv[..., 1] / 255.0
    v = hsv[..., 2] / 255.0
    bg_tol = float(config.color_detection.get("background_tolerance", 12))
    if alpha is not None:
        a = np.asarray(alpha, dtype=bool)
        # a fully opaque "alpha" is just a flattened RGBA file, not a cutout
        keep = a if a.mean() <= 0.98 else None
        if keep is None:
            bg = background_rgb(rgb)
            keep = np.linalg.norm(rgb - bg, axis=2) > bg_tol
    else:
        # no alpha: the object is everything that differs from the background
        bg = background_rgb(rgb)
        keep = np.linalg.norm(rgb - bg, axis=2) > bg_tol
    if keep.sum() < config.color_rules["min_pixels"]:
        # the product is (almost) the same tone as the background, e.g. a white
        # bag on a light-grey studio background: treat it as background-coloured
        keep = np.zeros(rgb.shape[:2], dtype=bool)
    return rgb, h, s, v, keep


def object_rgb(img: Image.Image, alpha: np.ndarray | None, config: Config) -> tuple[float, float, float]:
    """Dominant object colour (mode of quantised pixels), not a blend of the
    body with shadows, edges and hardware."""
    rgb, _, _, _, keep = color_stats(img, alpha, config)
    if keep.sum() == 0:
        return tuple(float(x) for x in background_rgb(rgb))
    px = rgb[keep]
    q = np.clip((px // 16).astype(np.int32), 0, 15)
    keys = q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]
    counts = np.bincount(keys, minlength=4096)
    sel = px[keys == int(counts.argmax())]
    return tuple(float(x) for x in np.median(sel, axis=0))


def _name_hsv(h: float, s: float, v: float, v_dark: float, rules: dict) -> str:
    if v_dark < rules["dark_value"]:
        if s < rules["black_max_s"]:
            return "black"
        if h >= rules["hue_red_high"] or h < rules["hue_brown_high"]:
            return "brown"
        if rules["hue_brown_high"] <= h < rules["hue_green_high"]:
            return "green" if s >= rules["colored_min_s"] else "black"
        if rules["hue_green_high"] <= h < rules["hue_teal_high"]:
            return "teal" if s >= rules["colored_min_s"] else "black"
        if rules["hue_teal_high"] <= h < rules["hue_blue_high"]:
            return "navy" if s >= rules["colored_min_s"] else "black"
        if rules["hue_blue_high"] <= h < rules["hue_red_high"]:
            return "purple" if s >= rules["colored_min_s"] else "black"
    if s < rules["gray_max_s"]:
        return "white" if v >= rules["gray_max_v"] else "gray"
    if (h >= rules["hue_red_high"] or h < rules["hue_red_low"]) and s > rules["red_min_s"]:
        return "red"
    if rules["hue_red_low"] <= h < rules["hue_brown_high"] and s >= rules["warm_min_s"]:
        if v < rules["brown_max_v"]:
            return "brown"
        return "orange" if s > rules["orange_min_s"] else "beige"
    if rules["hue_brown_high"] <= h < rules["hue_yellow_high"]:
        return "yellow"
    if rules["hue_yellow_high"] <= h < rules["hue_green_high"]:
        return "green"
    if rules["hue_green_high"] <= h < rules["hue_teal_high"]:
        return "teal"
    if rules["hue_teal_high"] <= h < rules["hue_blue_high"]:
        return "navy" if v < rules["navy_max_v"] else "blue"
    if rules["hue_blue_high"] <= h < rules["hue_purple_high"]:
        return "purple"
    if rules["hue_purple_high"] <= h < rules["hue_pink_high"]:
        return "pink"
    return "red" if s > rules["red_min_s"] else "brown"


def detect_color(img: Image.Image, alpha: np.ndarray | None, config: Config) -> str:
    rules = config.color_rules
    _, _, _, v, keep = color_stats(img, alpha, config)
    if keep.sum() == 0:
        # white/ivory product on a bright background: use the background tone
        bg = background_rgb(np.asarray(img.convert("RGB"), dtype=np.float32))
        hue, sat, val = rgb_to_hsv(bg)
        if sat < rules["gray_max_s"]:
            return "white" if val > rules["gray_max_v"] else "gray"
        return _name_hsv(hue, sat, val, val, rules)
    dom = object_rgb(img, alpha, config)
    hue, sat, val = rgb_to_hsv(dom)
    v_dark = float(np.percentile(v[keep], rules["dark_percentile"]))
    return _name_hsv(hue, sat, val, v_dark, rules)


__all__ = [
    "load_for_color",
    "background_rgb",
    "color_stats",
    "object_rgb",
    "detect_color",
]
