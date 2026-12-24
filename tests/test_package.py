from PIL import Image

import image_processor  # noqa: F401  (registers HEIF/HEIC support)


def test_heif_opener_is_registered():
    extensions = Image.registered_extensions()
    assert ".heic" in extensions
    assert ".heif" in extensions
