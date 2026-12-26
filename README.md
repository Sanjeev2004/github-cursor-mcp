# github-cursor-mcp — GitHub ↔ Cursor Shared Engineering Memory

Standalone MCP server (zero runtime dependencies, Python 3.10+ stdlib only) that shares issues, PR review comments, affected files, root causes, and bug fixes between GitHub and Cursor using its own SQLite WAL temporal knowledge graph (`~/.github-cursor-mcp/memory.db`, override with `GITHUB_CURSOR_DB`).

## Tools (9)
- `ingest_github_issue` — Store/update issue state, labels, and mentioned files; flags injection-like external bodies as `untrusted`.
- `ingest_pr_review` — Store PR reviews, changed files, and auto-link `Fixes #N` issues (auto-closing linked issues when merged).
- `record_bug_fix` — Record root cause + fix summary + affected files from Cursor.
- `sync_github_repo` — Optional live sync from GitHub REST API (`GITHUB_TOKEN` optional).
- `search_engineering_memory` — Hybrid search (BM25 + hashed embeddings + 2-hop graph expansion).
- `get_file_history` — All issues, PRs, and bug fixes touching a file path.
- `get_issue_timeline` — Temporal history of an issue or PR.
- `forget_github_memory` — Tombstone soft-delete with audit log.
- `github_memory_stats` — Namespace counts.

## Quick start
```bash
cd github-cursor-mcp
python3 scripts/demo.py
python3 -m unittest discover -s tests -v
python3 eval/run_eval.py
python3 -m github_cursor_mcp serve-http --port 8766
```
