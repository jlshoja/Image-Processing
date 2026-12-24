from pathlib import Path

from image_processor.color_naming import canonical_color, color_ref
from image_processor.text import is_featured, norm_code, norm_text, slug, strip_count


def test_norm_text_unifies_arabic_variants_and_zwnj():
    assert norm_text("كرمي") == norm_text("کرمی")
    assert norm_text("نسکافه\u200cای") == "نسکافه ای"


def test_strip_count_removes_trailing_numbers():
    assert strip_count("آبی ۱") == "آبی"
    assert strip_count("قرمز 2") == "قرمز"
    assert strip_count("۱") == ""


def test_norm_code_handles_excel_floats_and_persian_digits():
    assert norm_code(1234.0) == "1234"
    assert norm_code("۱۲۳۴") == "1234"
    assert norm_code(" ab 12 ") == "AB12"


def test_is_featured(config):
    keywords = config.files["featured_keywords"]
    assert is_featured(Path("x/main.jpg"), keywords)
    assert is_featured(Path("x/IMG-Hero.png"), keywords)
    assert not is_featured(Path("x/IMG_001.jpg"), keywords)


def test_slug_strips_accents_instead_of_dropping_letters():
    assert slug("Café au lait / Nescafé") == "cafe-au-lait-nescafe"


def test_canonical_color(config):
    assert canonical_color("navy-blue", config) == "navy"
    assert canonical_color("off-white", config) == "white"
    assert canonical_color("nescafe", config) == "coffee"
    assert canonical_color("light-blue", config) == "light-blue"


def test_cafe_au_lait_keeps_its_name_and_has_a_reference(config):
    name = canonical_color(slug("Café au lait / Nescafé"), config)
    assert name == "cafe-au-lait"
    for color in ("walnut", "mocha", "cafe-au-lait"):
        assert color_ref(color, config) is not None
