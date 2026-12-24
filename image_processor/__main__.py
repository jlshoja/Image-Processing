"""Allow running the application with ``python -m image_processor``."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
