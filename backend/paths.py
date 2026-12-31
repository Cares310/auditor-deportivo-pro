from __future__ import annotations

import shutil
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_bundle_dir() -> Path:
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent.parent


def get_data_dir() -> Path:
    if is_frozen():
        data_dir = Path(sys.executable).resolve().parent / "datos_auditor"
    else:
        data_dir = Path(__file__).resolve().parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    _ensure_default_aliases(data_dir)
    return data_dir


def _ensure_default_aliases(data_dir: Path) -> None:
    target = data_dir / "aliases.json"
    if target.exists():
        return
    default_src = get_bundle_dir() / "default_data" / "aliases.json"
    if not default_src.exists():
        default_src = Path(__file__).resolve().parent / "data" / "aliases.json"
    if default_src.exists():
        try:
            shutil.copy2(str(default_src), str(target))
        except OSError:
            pass


def get_frontend_dist() -> Path:
    if is_frozen():
        return get_bundle_dir() / "frontend_dist"
    return Path(__file__).resolve().parent.parent / "frontend" / "dist"
