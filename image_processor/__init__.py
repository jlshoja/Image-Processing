"""Luxbaz product image processing application.

Workflow stages:
- ``convert``: compress original photos to WebP under 100 KB for AI editing.
- ``process``: recognize Persian filename labels, match colors and write final
  site-ready WebP files under 100 KB.
"""
import pillow_heif

pillow_heif.register_heif_opener()

__version__ = "3.0.0"
