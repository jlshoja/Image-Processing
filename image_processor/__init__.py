"""Luxbaz product image processing application.

Two workflows:
- ``convert``: convert source images to WebP under a size limit.
- ``process``: name Photoroom product photos by their product color.
"""
import pillow_heif

pillow_heif.register_heif_opener()

__version__ = "2.0.0"
