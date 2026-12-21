"""Filesystem locations used by the launcher."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Veloce Launcher"
APP_VERSION = "1.0.0"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def get_base_dir() -> Path:
    """Directory for user data: next to the EXE when frozen, project root otherwise."""
    override = os.environ.get("VELOCE_DATA_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts: str) -> Path:
    """Bundled read-only resources (web UI, default assets)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parent.parent
    return base.joinpath(*parts)


def get_default_minecraft_dir() -> str:
    if os.name == "nt":
        return str(Path(os.path.expanduser("~")) / "AppData" / "Roaming" / ".minecraft")
    return str(Path.home() / ".minecraft")
