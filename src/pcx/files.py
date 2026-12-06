"""Safe file handling: only expected file types, size limits, read only."""
from __future__ import annotations

from pathlib import Path

MAX_BYTES = 20 * 1024 * 1024
ALLOWED = {".csv", ".txt", ".xlsx"}


class UnsafeFile(ValueError):
    pass


def check(path: Path) -> Path:
    """Refuses unexpected extensions, links, and files over 20 MB (a malformed or hostile file
    cannot make the program read gigabytes). Returns the path."""
    if path.suffix.lower() not in ALLOWED:
        raise UnsafeFile(f"{path.name}: unexpected file type {path.suffix}")
    if path.is_symlink():
        raise UnsafeFile(f"{path.name}: links are not followed")
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise UnsafeFile(f"{path.name}: {size} bytes is over the 20 MB limit")
    return path


def read_text(path: Path) -> list[str]:
    check(path)
    return path.read_text(encoding="cp1252", errors="replace").splitlines()
