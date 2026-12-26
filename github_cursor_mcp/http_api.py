"""REST + GitHub Webhook API (stdlib http.server) for github-cursor-mcp."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .service import GitHubCursorMemory

MAX_BODY = 64 * 1024


def make_handler(svc: GitHubCursorMemory, token: str | None, webhook_secret: str | None = None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code: int, payload: object):
            body = json.dumps(payload, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authed(self) -> bool:
            if not token:
                return True
            return self.headers.get("Authorization", "") == f"Bearer {token}"

        def _read_raw(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                raise ValueError("request body too large")
            return self.rfile.read(length) if length else b"{}"

        def _verify_sig(self, raw: bytes) -> bool:
            if not webhook_secret:
                return True
            sig = self.headers.get("X-Hub-Signature-256", "")
            expected = "sha256=" + hmac.new(webhook_secret.encode(), raw, hashlib.sha256).hexdigest()
            return hmac.compare_digest(sig, expected)

        def do_GET(self):
            parsed = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(parsed.query).items()}
            ns = q.get("namespace", "github")
            try:
                if parsed.path == "/health":
                    return self._send(200, {"status": "ok", "server": "github-cursor-mcp"})
                if not self._authed():
                    return self._send(401, {"error": "unauthorized"})
                if parsed.path == "/stats":
                    return self._send(200, svc.github_memory_stats(q.get("namespace", "github")))
                if parsed.path == "/search":
                    return self._send(200, svc.search_engineering_memory(
                        q.get("q", ""), namespace=ns, limit=int(q.get("limit", 8)),
                        include_history=q.get("include_history") == "true",
                    ))
                if parsed.path == "/file":
                    return self._send(200, svc.get_file_history(q.get("path", ""), namespace=ns))
                if parsed.path == "/timeline":
                    return self._send(200, svc.get_issue_timeline(
                        q.get("repo", ""), int(q.get("number", 0)),
                        kind=q.get("kind", "issue"), namespace=ns,
                    ))
                return self._send(404, {"error": "not found"})
            except (ValueError, TypeError) as exc:
                return self._send(400, {"error": str(exc)})

        def do_POST(self):
            parsed = urlparse(self.path)
            try:
                raw = self._read_raw()
                if parsed.path == "/webhook/github":
                    if not self._verify_sig(raw):
                        return self._send(401, {"error": "invalid webhook signature"})
                    body = json.loads(raw or b"{}")
                    ev = self.headers.get("X-GitHub-Event", "issues")
                    return self._send(201, svc.ingest_webhook_payload(ev, body))
                if not self._authed():
                    return self._send(401, {"error": "unauthorized"})
                body = json.loads(raw or b"{}")
                ns = body.get("namespace", "github")
                if parsed.path == "/issues":
                    return self._send(201, svc.ingest_github_issue(
                        body["repo"], body["number"], body["title"],
                        body=body.get("body", ""), state=body.get("state", "open"),
                        author=body.get("author", "github-user"), labels=body.get("labels"),
                        linked_files=body.get("linked_files"), namespace=ns,
                        source=body.get("source", "github"),
                    ))
                if parsed.path == "/prs":
                    return self._send(201, svc.ingest_pr_review(
                        body["repo"], body["pr_number"], body["title"],
                        state=body.get("state", "open"), author=body.get("author", "github-user"),
                        reviewer=body.get("reviewer"), comments=body.get("comments"),
                        files_changed=body.get("files_changed"), fixes_issue=body.get("fixes_issue"),
                        decision=body.get("decision"), namespace=ns, source=body.get("source", "github"),
                    ))
                if parsed.path == "/fixes":
                    return self._send(201, svc.record_bug_fix(
                        body["repo"], body["bug_summary"], body["root_cause"], body["fix_summary"],
                        files=body.get("files"), commit_or_pr=body.get("commit_or_pr"),
                        issue_number=body.get("issue_number"), namespace=ns,
                        source=body.get("source", "cursor"),
                    ))
                return self._send(404, {"error": "not found"})
            except KeyError as exc:
                return self._send(400, {"error": f"missing field: {exc}"})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                return self._send(400, {"error": str(exc)})

    return Handler


def serve_http(
    svc: GitHubCursorMemory | None = None,
    host: str = "127.0.0.1",
    port: int = 8766,
    token: str | None = None,
    webhook_secret: str | None = None,
) -> ThreadingHTTPServer:
    svc = svc or GitHubCursorMemory()
    token = token if token is not None else os.environ.get("SHARED_MEMORY_TOKEN")
    webhook_secret = webhook_secret if webhook_secret is not None else os.environ.get("GITHUB_WEBHOOK_SECRET")
    return ThreadingHTTPServer((host, port), make_handler(svc, token, webhook_secret))


def run_http(host: str = "127.0.0.1", port: int = 8766, svc: GitHubCursorMemory | None = None) -> None:
    server = serve_http(svc=svc, host=host, port=port)
    print(f"github-cursor-mcp HTTP API on http://{host}:{port} (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
