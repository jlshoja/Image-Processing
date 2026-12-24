"""Luxbaz product image processing application.

Workflow stages:
- ``convert``: compress original photos to WebP under 100 KB for AI editing.
- ``process``: name AI-edited product photos by their product color.
- ``finalize``: convert processed photos to WebP under 100 KB for website upload.
"""
import pillow_heif

pillow_heif.register_heif_opener()

__version__ = "2.1.0"
