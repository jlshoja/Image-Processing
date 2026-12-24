import numpy as np
import pytest
from PIL import Image

from image_processor.color_detection import detect_color, object_rgb
from image_processor.color_math import rgb_hex
from image_processor.color_naming import assign_colors, color_ref
from image_processor.database import resolve_color
from image_processor.text import norm_text


def on_white(color, size=200, box=100):
    img = Image.new("RGB", (size, size), (255, 255, 255))
    off = (size - box) // 2
    img.paste(Image.new("RGB", (box, box), color), (off, off))
    return img


def match_single(img, allowed, config, alpha=None):
    rgb = object_rgb(img, alpha, config)
    detected = detect_color(img, alpha, config)
    assigned = assign_colors([rgb], allowed, config)[0]
    return assigned or detected, detected, rgb_hex(rgb)


def test_resolve_color_ignores_counts_and_matches_whole_words():
    cmap = {
        norm_text("آبی"): "blue",
        norm_text("آبی روشن"): "light-blue",
        norm_text("نسکافه ای"): "nescafe",
        norm_text("رز"): "rose",
    }
    assert resolve_color("آبی ۱", cmap) == "blue"
    assert resolve_color("آبی روشن 2", cmap) == "light-blue"
    assert resolve_color("نسکافه‌ای ۲", cmap) == "nescafe"
    # "رز" must not match inside another word
    assert resolve_color("گلرزی", cmap) is None
    assert resolve_color("", cmap) is None


@pytest.mark.parametrize(
    "rgb, expected",
    [
        ((200, 30, 30), "red"),
        ((40, 90, 180), "blue"),
        ((20, 20, 20), "black"),
        ((128, 128, 128), "gray"),
    ],
)
def test_detect_color_ignores_white_background(config, rgb, expected):
    assert detect_color(on_white(rgb), None, config) == expected


def test_detect_color_respects_alpha_mask(config):
    img = on_white((200, 30, 30), size=200, box=100)
    alpha = np.zeros((200, 200), dtype=bool)
    alpha[50:150, 50:150] = True
    assert detect_color(img, alpha, config) == "red"


def test_color_matching_exact_match_wins(config):
    allowed = [("dark-red", color_ref("dark-red", config)), ("red", color_ref("red", config))]
    color, detected, _ = match_single(on_white((200, 30, 30)), allowed, config)
    assert (color, detected) == ("red", "red")


def test_color_matching_uses_nearest_when_not_allowed(config):
    # beige is detected, the product only has cream / brown -> cream
    allowed = [("brown", color_ref("brown", config)), ("cream", color_ref("cream", config))]
    color, detected, _ = match_single(on_white((222, 211, 178)), allowed, config)
    assert detected == "beige"
    assert color == "cream"


def test_color_matching_chooses_closest_of_partial_matches(config):
    allowed = [
        ("light-blue", color_ref("light-blue", config)),
        ("dark-blue", color_ref("dark-blue", config)),
    ]
    color, detected, _ = match_single(on_white((30, 60, 125)), allowed, config)
    assert detected == "blue"
    assert color == "dark-blue"


def test_color_matching_without_allowed_returns_detected(config):
    color, detected, hexcode = match_single(on_white((200, 30, 30)), [], config)
    assert color == detected == "red"
    assert hexcode.startswith("#")


def test_brown_object_maps_to_walnut_or_mocha_not_navy(config):
    allowed = [("navy", color_ref("navy", config)), ("mocha", color_ref("mocha", config))]
    color, _, _ = match_single(on_white((111, 78, 55)), allowed, config)
    assert color == "mocha"


# real colors measured on FA-1959 photos (median of the bag pixels)
FA_1959 = ["black", "cream", "cafe-au-lait", "pistachio", "emerald", "navy"]


@pytest.mark.parametrize(
    "rgb, expected",
    [
        ((32, 29, 27), "black"),
        ((37, 60, 38), "emerald"),        # dark green was matched to black before
        ((54, 59, 75), "navy"),           # navy bag was "detected black"
        ((72, 98, 72), "emerald"),        # green bag was "detected black"
        ((178, 146, 116), "cafe-au-lait"),
        ((129, 137, 105), "pistachio"),   # sage green was matched to cafe-au-lait
        ((219, 191, 154), "cream"),
        ((37, 40, 54), "navy"),
    ],
)
def test_fa_1959_real_colors(config, rgb, expected):
    allowed = [(n, color_ref(n, config)) for n in FA_1959]
    color, _, _ = match_single(on_white(rgb), allowed, config)
    assert color == expected
