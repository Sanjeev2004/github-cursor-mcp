"""CLI for github-cursor-mcp."""
from __future__ import annotations

import argparse
import json
import sys

from .http_api import run_http
from .mcp_server import serve_stdio
from .service import GitHubCursorMemory


def _print(obj):
    print(json.dumps(obj, indent=2, default=str))


def run_demo(svc: GitHubCursorMemory) -> dict:
    ns = "demo-github"
    repo = "sanjeev/shared-memory"
    out = {}
    out["1_issue_opened"] = svc.ingest_github_issue(
        repo, 42, "SQLite lock error under concurrent writes in mcp_server.py",
        body="Seeing database is locked when Cursor and Claude write simultaneously.",
        state="open", labels=["bug", "sqlite"], namespace=ns,
    )
    out["2_pr_review"] = svc.ingest_pr_review(
        repo, 55, "Enable WAL mode and short transactions (Fixes #42)",
        state="merged", author="sanjeev", reviewer="alex",
        comments=["Verified WAL mode resolves lock contention in store.py."],
        files_changed=["shared_memory_mcp/store.py"], decision="approved", namespace=ns,
    )
    out["3_cursor_fix_note"] = svc.record_bug_fix(
        repo, "SQLite lock error under concurrent writes",
        root_cause="Default DELETE journal mode blocked concurrent readers/writers.",
        fix_summary="Enabled PRAGMA journal_mode=WAL in MemoryStore._init_schema.",
        files=["shared_memory_mcp/store.py"], commit_or_pr="PR#55",
        issue_number=42, namespace=ns, source="cursor",
    )
    out["4_cursor_search"] = svc.search_engineering_memory(
        "SQLite database locked fix store.py", namespace=ns, limit=5
    )
    out["5_issue_timeline"] = [
        {k: f[k] for k in ("subject", "predicate", "object", "source", "currently_valid", "valid_to")}
        for f in svc.get_issue_timeline(repo, 42, kind="issue", namespace=ns)
    ]
    out["6_stats"] = svc.github_memory_stats(namespace=ns)
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="github-cursor-mcp")
    parser.add_argument("--db", help="SQLite path (default: $GITHUB_CURSOR_DB or ~/.github-cursor-mcp/memory.db)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("serve-mcp", help="MCP JSON-RPC over stdio (Cursor)")
    p = sub.add_parser("serve-http", help="REST + GitHub webhook API")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8766)
    p = sub.add_parser("search"); p.add_argument("query")
    p.add_argument("--namespace", default="github"); p.add_argument("--limit", type=int, default=8)
    p.add_argument("--history", action="store_true")
    p = sub.add_parser("sync-repo"); p.add_argument("repo")
    p.add_argument("--namespace", default="github"); p.add_argument("--limit", type=int, default=10)
    p = sub.add_parser("timeline"); p.add_argument("repo"); p.add_argument("number", type=int)
    p.add_argument("--kind", choices=["issue", "pr"], default="issue")
    p.add_argument("--namespace", default="github")
    sub.add_parser("demo", help="GitHub <-> Cursor bug & PR review demo")
    args = parser.parse_args(argv)

    svc = GitHubCursorMemory(args.db)
    try:
        if args.cmd == "serve-mcp":
            serve_stdio(svc)
        elif args.cmd == "serve-http":
            run_http(args.host, args.port, svc=svc)
        elif args.cmd == "search":
            _print(svc.search_engineering_memory(
                args.query, namespace=args.namespace, limit=args.limit, include_history=args.history
            ))
        elif args.cmd == "sync-repo":
            _print(svc.sync_github_repo(args.repo, limit=args.limit, namespace=args.namespace))
        elif args.cmd == "timeline":
            _print(svc.get_issue_timeline(args.repo, args.number, kind=args.kind, namespace=args.namespace))
        elif args.cmd == "demo":
            _print(run_demo(svc))
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        svc.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
