"""Resolve the standalone SQLite DB path for github-cursor-mcp."""
from __future__ import annotations

import os
from pathlib import Path


def resolve_db_path(explicit: str | Path | None = None) -> Path:
    if explicit:
        return Path(explicit).expanduser()
    env = os.environ.get("GITHUB_CURSOR_DB")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".github-cursor-mcp" / "memory.db"
