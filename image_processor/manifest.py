"""Processing manifest: load/save and mapping source files to outputs.

The manifest is the declared-image record downstream import relies on, so
it is never half-written: saves go to a temporary file in the same folder,
are flushed to disk, and then atomically replace the previous manifest.
A corrupt or truncated manifest is a clear stop before anything is
processed (the file is left untouched for manual repair) rather than a
silent fresh start that could reprocess or duplicate healthy outputs.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import Config


def load_manifest(config: Config) -> dict:
    path = config.manifest_path
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(
            "خطا: فایل مانیفست ناقص یا خراب است؛ هیچ عکسی پردازش نشد و "
            "فایل دست نخورد. آن را اصلاح یا حذف کنید و دوباره اجرا کنید. "
            f"(manifest unreadable or incomplete: {path}: {exc})"
        ) from exc
    if not isinstance(data, dict):
        raise SystemExit(
            "خطا: فایل مانیفست درست نیست؛ هیچ عکسی پردازش نشد و فایل "
            "دست نخورد. آن را اصلاح یا حذف کنید و دوباره اجرا کنید. "
            f"(manifest is not a JSON object: {path})"
        )
    return data


def save_manifest(manifest: dict, config: Config) -> None:
    path = config.manifest_path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("w", encoding="utf-8") as fh:
            fh.write(json.dumps(manifest, indent=2, ensure_ascii=False))
            fh.flush()
            os.fsync(fh.fileno())
        tmp.replace(path)
    except BaseException:
        # The previous manifest (if any) is still intact; never leave a
        # half-written temporary file behind to be mistaken for it.
        try:
            if tmp.is_file():
                tmp.unlink()
        except OSError:
            pass
        raise


def source_key(src: Path, config: Config) -> str:
    return src.relative_to(config.ai_edited_dir).as_posix()


def manifest_records(manifest: dict) -> list[dict]:
    return [
        dict(entry, source=key)
        for key, entry in manifest.items()
        if isinstance(entry, dict) and entry.get("output")
    ]
