"""Backward-compatible CLI entry point.

Prefer ``python -m image_processor [convert|process]``; this wrapper keeps
existing commands (``python process_images.py ...`` and ``run.bat``) working.
"""
from image_processor.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
