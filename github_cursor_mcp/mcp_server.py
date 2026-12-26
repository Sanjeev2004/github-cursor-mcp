"""Hand-rolled MCP JSON-RPC 2.0 stdio server for github-cursor-mcp."""
from __future__ import annotations

import json
import sys
from typing import Any

from .service import GitHubCursorMemory

SERVER_INFO = {"name": "github-cursor-mcp", "version": "1.0.0"}
PROTOCOL_VERSION = "2024-11-05"

_STR = {"type": "string"}
_INT = {"type": "integer"}
_ARR_STR = {"type": "array", "items": _STR}
_NS = {"type": "string", "default": "github", "description": "Namespace isolating a repo or workspace"}
_SRC = {"type": "string", "default": "cursor", "description": "Provenance source: github, cursor, or cli"}

TOOLS = [
    {
        "name": "ingest_github_issue",
        "description": "Store or update a GitHub issue in shared temporal memory; status changes supersede prior status, and prompt-injection-like text is flagged untrusted.",
        "inputSchema": {
            "type": "object",
            "required": ["repo", "number", "title"],
            "properties": {
                "repo": _STR,
                "number": _INT,
                "title": _STR,
                "body": _STR,
                "state": {"type": "string", "enum": ["open", "closed"]},
                "author": _STR,
                "labels": _ARR_STR,
                "linked_files": _ARR_STR,
                "namespace": _NS,
                "source": _SRC,
            },
        },
    },
    {
        "name": "ingest_pr_review",
        "description": "Store a GitHub PR, review comments, changed files, and issue links (e.g. 'Fixes #12') into the shared temporal knowledge graph.",
        "inputSchema": {
            "type": "object",
            "required": ["repo", "pr_number", "title"],
            "properties": {
                "repo": _STR,
                "pr_number": _INT,
                "title": _STR,
                "state": {"type": "string", "enum": ["open", "merged", "closed", "draft"]},
                "author": _STR,
                "reviewer": _STR,
                "comments": _ARR_STR,
                "files_changed": _ARR_STR,
                "fixes_issue": _INT,
                "decision": _STR,
                "namespace": _NS,
                "source": _SRC,
            },
        },
    },
    {
        "name": "record_bug_fix",
        "description": "Record a bug, root cause, affected files, and fix commit/PR from Cursor or CI so future coding sessions recall past fixes.",
        "inputSchema": {
            "type": "object",
            "required": ["repo", "bug_summary", "root_cause", "fix_summary"],
            "properties": {
                "repo": _STR,
                "bug_summary": _STR,
                "root_cause": _STR,
                "fix_summary": _STR,
                "files": _ARR_STR,
                "commit_or_pr": _STR,
                "issue_number": _INT,
                "namespace": _NS,
                "source": _SRC,
            },
        },
    },
    {
        "name": "sync_github_repo",
        "description": "Optionally fetch recent issues and PRs from GitHub REST API (uses GITHUB_TOKEN if set) into shared memory.",
        "inputSchema": {
            "type": "object",
            "required": ["repo"],
            "properties": {
                "repo": _STR,
                "include_issues": {"type": "boolean"},
                "include_prs": {"type": "boolean"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 30},
                "namespace": _NS,
            },
        },
    },
    {
        "name": "search_engineering_memory",
        "description": "Hybrid search (BM25 + hashed embeddings + 2-hop graph expansion) over issues, PR reviews, root causes, and bug fixes.",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": _STR,
                "namespace": _NS,
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                "include_history": {"type": "boolean"},
            },
        },
    },
    {
        "name": "get_file_history",
        "description": "Retrieve all stored issues, PRs, and bug fixes touching a specific file or module.",
        "inputSchema": {
            "type": "object",
            "required": ["path"],
            "properties": {"path": _STR, "namespace": _NS},
        },
    },
    {
        "name": "get_issue_timeline",
        "description": "Full temporal history of a GitHub issue or PR, including superseded statuses and linked fixes.",
        "inputSchema": {
            "type": "object",
            "required": ["repo", "number"],
            "properties": {
                "repo": _STR,
                "number": _INT,
                "kind": {"type": "string", "enum": ["issue", "pr"]},
                "namespace": _NS,
            },
        },
    },
    {
        "name": "forget_github_memory",
        "description": "Soft-delete (tombstone) a fact, entity, or episode with an audit entry.",
        "inputSchema": {
            "type": "object",
            "required": ["target_id"],
            "properties": {
                "target_id": _STR,
                "kind": {"type": "string", "enum": ["fact", "entity", "episode"]},
                "source": _SRC,
            },
        },
    },
    {
        "name": "github_memory_stats",
        "description": "Return counts of entities, current/historical facts, tombstones, episodes, and audit entries.",
        "inputSchema": {"type": "object", "properties": {"namespace": _NS}},
    },
]

_ALLOWED = {t["name"]: set(t["inputSchema"]["properties"]) for t in TOOLS}
_REQUIRED = {t["name"]: t["inputSchema"].get("required", []) for t in TOOLS}


def call_tool(svc: GitHubCursorMemory, name: str, args: dict[str, Any]):
    if name not in _ALLOWED:
        raise ValueError(f"unknown tool: {name}")
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    unknown = set(args) - _ALLOWED[name]
    if unknown:
        raise ValueError(f"unknown arguments for {name}: {sorted(unknown)}")
    for req in _REQUIRED[name]:
        if req not in args:
            raise ValueError(f"missing required argument: {req}")

    ns = args.get("namespace", "github")
    if name == "ingest_github_issue":
        return svc.ingest_github_issue(
            args["repo"], args["number"], args["title"],
            body=args.get("body", ""), state=args.get("state", "open"),
            author=args.get("author", "github-user"), labels=args.get("labels"),
            linked_files=args.get("linked_files"), namespace=ns,
            source=args.get("source", "github"),
        )
    if name == "ingest_pr_review":
        return svc.ingest_pr_review(
            args["repo"], args["pr_number"], args["title"],
            state=args.get("state", "open"), author=args.get("author", "github-user"),
            reviewer=args.get("reviewer"), comments=args.get("comments"),
            files_changed=args.get("files_changed"), fixes_issue=args.get("fixes_issue"),
            decision=args.get("decision"), namespace=ns, source=args.get("source", "github"),
        )
    if name == "record_bug_fix":
        return svc.record_bug_fix(
            args["repo"], args["bug_summary"], args["root_cause"], args["fix_summary"],
            files=args.get("files"), commit_or_pr=args.get("commit_or_pr"),
            issue_number=args.get("issue_number"), namespace=ns,
            source=args.get("source", "cursor"),
        )
    if name == "sync_github_repo":
        return svc.sync_github_repo(
            args["repo"], include_issues=args.get("include_issues", True),
            include_prs=args.get("include_prs", True),
            limit=args.get("limit", 10), namespace=ns,
        )
    if name == "search_engineering_memory":
        return svc.search_engineering_memory(
            args["query"], namespace=ns, limit=args.get("limit", 8),
            include_history=args.get("include_history", False),
        )
    if name == "get_file_history":
        return svc.get_file_history(args["path"], namespace=ns)
    if name == "get_issue_timeline":
        return svc.get_issue_timeline(
            args["repo"], args["number"], kind=args.get("kind", "issue"), namespace=ns
        )
    if name == "forget_github_memory":
        return svc.forget_github_memory(
            args["target_id"], kind=args.get("kind", "fact"),
            source=args.get("source", "cursor"),
        )
    if name == "github_memory_stats":
        return svc.github_memory_stats(namespace=args.get("namespace", "github"))
    raise ValueError(f"unknown tool: {name}")


def handle_message(svc: GitHubCursorMemory, msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method", "")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    def ok(result):
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code, message):
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return ok({
            "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        try:
            res = call_tool(svc, params.get("name", ""), params.get("arguments") or {})
        except (ValueError, TypeError) as exc:
            return ok({"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True})
        return ok({
            "content": [{"type": "text", "text": json.dumps(res, indent=2, default=str)}],
            "isError": False,
        })
    if msg_id is None:
        return None
    return err(-32601, f"method not found: {method}")


def serve_stdio(svc: GitHubCursorMemory | None = None, stdin=None, stdout=None) -> None:
    svc = svc or GitHubCursorMemory()
    stdin = stdin or sys.stdin.buffer
    stdout = stdout or sys.stdout
    while True:
        line = stdin.readline()
        if not line:
            break
        if isinstance(line, bytes):
            line = line.decode("utf-8", "replace")
        line = line.strip()
        if not line:
            continue
        if line.lower().startswith("content-length:"):
            length = int(line.split(":", 1)[1].strip())
            stdin.readline()
            body = stdin.read(length)
            if isinstance(body, bytes):
                body = body.decode("utf-8", "replace")
            line = body
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle_message(svc, msg)
        if response is not None:
            stdout.write(json.dumps(response) + "\n")
            stdout.flush()
