import numpy as np
from PIL import Image

from image_processor.converter import compress, convert, find_sources


def solid(color, size=(120, 120)):
    return Image.new("RGB", size, color)


def test_compress_leaves_file_that_fits_limit(tmp_path, config):
    rng = np.random.default_rng(0)
    arr = rng.integers(0, 256, (400, 400, 3), dtype=np.uint8)
    img = Image.fromarray(arr)
    dest = tmp_path / "noise.webp"
    limit = 40_000
    quality = compress(img, dest, config, max_bytes=limit)
    assert dest.stat().st_size <= limit
    assert quality >= config.encoding["quality_floor"]


def test_compress_small_image_uses_start_quality(tmp_path, config):
    dest = tmp_path / "flat.webp"
    assert compress(solid((10, 20, 30)), dest, config) == config.encoding["quality_start"]


def test_convert_handles_same_stem_collision(tmp_path, config):
    root = tmp_path / "src"
    (root / "P1").mkdir(parents=True)
    solid((10, 20, 30)).save(root / "P1" / "a.jpg")
    solid((30, 20, 10)).save(root / "P1" / "a.png")
    cfg = config.with_paths(source_dir=str(root), converted_dir=str(tmp_path / "conv"))
    out = convert(find_sources(cfg), cfg)
    assert len({p for p in out}) == 2
    assert all(p.exists() for p in out)
    assert not list((tmp_path / "conv").rglob("*.part.webp"))


def test_convert_preserves_originals(tmp_path, config):
    root = tmp_path / "src"
    (root / "P1").mkdir(parents=True)
    source = root / "P1" / "a.jpg"
    solid((10, 20, 30)).save(source)
    before = source.read_bytes()
    cfg = config.with_paths(source_dir=str(root), converted_dir=str(tmp_path / "conv"))
    out = convert(find_sources(cfg), cfg)
    assert out == [tmp_path / "conv" / "P1" / "a.webp"]
    assert source.read_bytes() == before
