#!/usr/bin/env python3
"""Demo: GitHub issue + PR review -> Cursor bug investigation & fix."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from github_cursor_mcp.cli import run_demo
from github_cursor_mcp.service import GitHubCursorMemory

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        svc = GitHubCursorMemory(Path(tmp) / "github_demo.db")
        try:
            print(json.dumps(run_demo(svc), indent=2, default=str))
        finally:
            svc.close()
