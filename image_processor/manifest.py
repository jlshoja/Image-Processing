"""Processing manifest: load/save and mapping source files to outputs."""
from __future__ import annotations

import json
from pathlib import Path

from .config import Config


def load_manifest(config: Config) -> dict:
    path = config.manifest_path
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def save_manifest(manifest: dict, config: Config) -> None:
    path = config.manifest_path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def source_key(src: Path, config: Config) -> str:
    return src.relative_to(config.photoroom_dir).as_posix()


def manifest_records(manifest: dict) -> list[dict]:
    return [
        dict(entry, source=key)
        for key, entry in manifest.items()
        if isinstance(entry, dict) and entry.get("output")
    ]
