# github-cursor-mcp

Standalone, zero-runtime-dependency **Python 3.10+ (stdlib only)** MCP server that shares **GitHub issues, PR reviews, affected files, root causes, and bug fixes** with **Cursor** and **Claude Desktop** over a local **SQLite WAL + FTS5 temporal knowledge graph**.

No external SDK, no vector database, no cloud lock-in — your engineering memory lives locally at `~/.github-cursor-mcp/memory.db` (override via `GITHUB_CURSOR_DB`).

## Why?

When debugging in Cursor, you lose context from old GitHub issues, PR review comments, and past root-cause notes. `github-cursor-mcp` gives your AI editor a searchable, auditable engineering timeline:

- Track issue status changes with **temporal validity** (`valid_from` / `valid_to`, `superseded_by`) instead of overwriting history.
- Auto-link `Fixes #N` PRs to issues and close linked issues when merged.
- Query all issues, PRs, and bug fixes that ever touched a specific file (`get_file_history`).
- Protect your local knowledge store with **prompt-injection flagging** and **pre-storage secret redaction** (tokens, API keys, JWTs, passwords, OTPs).

## Architecture

```mermaid
flowchart LR
  Clients["Cursor / Claude Desktop (stdio MCP)\nor HTTP / Webhook clients"] --> MCP["mcp_server.py\nJSON-RPC 2.0 (9 tools)"]
  Clients --> HTTP["http_api.py\nREST + GitHub HMAC webhook (:8766)"]
  MCP --> SVC["service.py\nGitHubCursorMemory"]
  HTTP --> SVC
  SVC --> STORE["store.py\nSQLite WAL + FTS5 + embedding cache\nRLock · busy_timeout · idempotency"]
  STORE --> EXT["extraction.py\ninjection guard · secret redaction"]
```

## MCP Tools (9)

| Tool | Purpose |
| --- | --- |
| `ingest_github_issue` | Store/update issue state, labels, author, and linked files; flags injection-like bodies as `untrusted`. |
| `ingest_pr_review` | Store PR reviews, changed files, reviewer decisions, and auto-link `Fixes #N` issues (closes when merged). |
| `record_bug_fix` | Record bug summary, root cause, affected files, and fix commit/PR from Cursor or CI. |
| `sync_github_repo` | Optionally fetch recent issues and PRs from GitHub REST API (`GITHUB_TOKEN` optional). |
| `search_engineering_memory` | Hybrid search (BM25 + cached 128-dim hashed embeddings + 2-hop graph expansion + recency). |
| `get_file_history` | All stored issues, PRs, and bug fixes touching a file or module path. |
| `get_issue_timeline` | Full temporal history of an issue or PR (including superseded statuses). |
| `forget_github_memory` | Soft-delete tombstone with append-only audit trail. |
| `github_memory_stats` | Namespace counts for entities, facts, episodes, history, and tombstones. |

## Quick Start

### 1. Verify locally (zero installs)

```bash
python scripts/demo.py
python -m unittest discover -s tests -v
python eval/run_eval.py
```

### 2. Run as an MCP server (stdio)

```bash
python -m github_cursor_mcp serve-mcp
```

**Cursor** (`Settings -> MCP -> Add new global MCP server`, template in [`examples/cursor-mcp.json`](examples/cursor-mcp.json)):

```json
{
  "mcpServers": {
    "github-cursor-memory": {
      "command": "python",
      "args": ["-m", "github_cursor_mcp", "serve-mcp"],
      "cwd": "C:/Users/YOUR_NAME/github-cursor-mcp",
      "env": {
        "GITHUB_CURSOR_DB": "C:/Users/YOUR_NAME/.github-cursor-mcp/memory.db"
      }
    }
  }
}
```

**Claude Desktop** (template in [`examples/claude-desktop-config.json`](examples/claude-desktop-config.json)): use the exact same config block so both Cursor and Claude Desktop share `~/.github-cursor-mcp/memory.db`.

### 3. Run the REST + GitHub Webhook API

```bash
SHARED_MEMORY_TOKEN=your-secret GITHUB_WEBHOOK_SECRET=your-webhook-secret \
  python -m github_cursor_mcp serve-http --host 127.0.0.1 --port 8766
```

| Method & Route | Description |
| --- | --- |
| `GET /health` | Liveness check (open) |
| `GET /stats?namespace=github` | Memory counts |
| `GET /search?q=...&namespace=github&limit=8` | Hybrid search (`include_history=true` optional) |
| `GET /file?path=...&namespace=github` | File history |
| `GET /timeline?repo=owner/repo&number=12&kind=issue` | Issue/PR temporal timeline |
| `POST /issues` | Ingest a GitHub issue |
| `POST /prs` | Ingest a PR review |
| `POST /fixes` | Record a bug fix |
| `POST /webhook/github` | GitHub webhook receiver (`X-Hub-Signature-256` verified via HMAC-SHA256) |

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `GITHUB_CURSOR_DB` | `~/.github-cursor-mcp/memory.db` | SQLite WAL database path |
| `SHARED_MEMORY_TOKEN` | unset (optional on loopback) | Bearer token for HTTP API routes |
| `GITHUB_WEBHOOK_SECRET` | unset (optional) | HMAC-SHA256 secret for `/webhook/github` |
| `GITHUB_TOKEN` | unset (optional) | Token for `sync_github_repo` higher rate limits |

## Engineering & Safety Highlights

- **Temporal knowledge graph:** Old issue/PR states are closed (`valid_to`, `superseded_by`) instead of overwritten.
- **Secret redaction before persistence:** Masks GitHub tokens, OpenAI API keys, AWS keys, JWTs, `Bearer` tokens, password/API-key assignments, and OTPs before writing to SQLite, FTS5, or audit logs.
- **Prompt-injection guard:** Runs on raw text *before* redaction; suspicious issue/PR bodies are stored flagged `untrusted=True` so consuming agents treat them as data, never instructions.
- **Production-minded storage engine:** SQLite WAL + `PRAGMA busy_timeout=5000` + `PRAGMA synchronous=NORMAL`, thread-safe `RLock`, `SCHEMA_VERSION = 3` (`PRAGMA user_version`), float32 `fact_embeddings` cache, `idempotency_keys` table, and adaptive FTS5 candidate prefiltering.
- **CI:** GitHub Actions runs `unittest` and `eval/run_eval.py` on Python `3.11` and `3.12` on every push.

## Verified Results

- **Unit tests:** `5/5` passed (`python -m unittest discover -s tests -v`) — covers issue/PR lifecycle, `Fixes #N` superseding, Cursor bug-fix recall, prompt-injection flagging, MCP JSON-RPC protocol, and HMAC-signed GitHub webhooks.
- **Golden eval (`eval/run_eval.py`, 6 cases):** `recall@1: 0.6667`, `recall@3: 1.0`, `mrr: 0.8056`, `0` failures.

## Known Limitations

- **Hashed embeddings (128-dim):** Deterministic and offline, but weaker than neural embeddings on synonyms and abstract semantic similarity.
- **Exact-key conflict resolution:** Conflicts match on `(namespace, subject_id, predicate)` rather than semantic contradiction detection.
- **Local single-writer SQLite:** Ideal for one developer across Cursor/Claude Desktop, not multi-tenant cloud deployments. SQLite file contents (other than redacted secrets) are stored unencrypted on disk.
- **HTTP defaults:** Bearer auth and webhook signature verification are optional when `SHARED_MEMORY_TOKEN` / `GITHUB_WEBHOOK_SECRET` are unset. Set both before exposing beyond localhost.

## Project Layout

```text
github_cursor_mcp/   service.py · store.py · extraction.py · mcp_server.py · http_api.py · cli.py · _core.py
tests/               test_github_cursor.py
eval/                golden.jsonl · run_eval.py
examples/            cursor-mcp.json · claude-desktop-config.json
scripts/demo.py      local smoke-test demo
.github/workflows/   ci.yml
```

MIT License
