import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from image_processor.config import Config  # noqa: E402


@pytest.fixture(scope="session")
def config() -> Config:
    return Config.load()
