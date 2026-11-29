"""Shared file hashing helpers for the read-only basis probes."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Iterable


def content_hash(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def file_hash(paths: Iterable[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(str(path).encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def code_hash(paths: Iterable[Path]) -> str:
    """Hash code content by filename, independent of the checkout path."""
    digest = hashlib.sha256()
    for path in sorted(paths, key=lambda item: item.name):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()
