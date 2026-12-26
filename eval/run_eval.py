#!/usr/bin/env python3
"""Golden-set retrieval evaluation for github-cursor-mcp."""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from github_cursor_mcp.service import GitHubCursorMemory


def seed(svc: GitHubCursorMemory, ns: str) -> None:
    svc.ingest_github_issue(
        "sanjeev/shared-memory", 42,
        "SQLite lock error under concurrent writes in store.py",
        body="Database locked during simultaneous writes.", state="open", namespace=ns,
    )
    svc.ingest_pr_review(
        "sanjeev/shared-memory", 55,
        "Enable WAL mode (Fixes #42)", state="merged", author="sanjeev", reviewer="alex",
        comments=["WAL mode verified."], files_changed=["shared_memory_mcp/store.py"],
        decision="approved", namespace=ns,
    )
    svc.record_bug_fix(
        "sanjeev/shared-memory", "SQLite database locked",
        root_cause="Default DELETE journal mode blocked concurrent writers.",
        fix_summary="Enabled PRAGMA journal_mode=WAL in store.py.",
        files=["shared_memory_mcp/store.py"], commit_or_pr="PR#55",
        issue_number=42, namespace=ns, source="cursor",
    )
    svc.record_bug_fix(
        "sanjeev/api-gateway", "auth.py token refresh race condition",
        root_cause="Parallel 401 retries refreshed token simultaneously.",
        fix_summary="Added single-flight mutex lock around token refresh in auth.py.",
        files=["auth.py"], commit_or_pr="PR#101", namespace=ns, source="cursor",
    )
    svc.ingest_github_issue(
        "sanjeev/api-gateway", 18,
        "Burst traffic bypasses sliding window in rate_limiter.py",
        body="Redis counter TTL reset on every increment.", state="open", namespace=ns,
    )
    svc.record_bug_fix(
        "sanjeev/api-gateway", "Docker CI build failure",
        root_cause="Missing build-essential for native wheel compilation.",
        fix_summary="Installed build-essential in Dockerfile builder stage.",
        files=["Dockerfile"], commit_or_pr="commit-a1b2c3", namespace=ns, source="cursor",
    )


def main() -> int:
    cases = [json.loads(line) for line in (ROOT / "eval" / "golden.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    with tempfile.TemporaryDirectory() as tmp:
        svc = GitHubCursorMemory(Path(tmp) / "eval.db")
        try:
            ns = "eval"
            seed(svc, ns)
            r1 = r3 = 0
            rr_sum = 0.0
            failures = []
            for c in cases:
                hits = svc.search_engineering_memory(c["query"], namespace=ns, limit=5)
                rank = None
                needle = c["expected_substr"].lower()
                for idx, h in enumerate(hits, 1):
                    blob = f"{h['subject']} {h['predicate']} {h['object']}".lower()
                    if needle in blob:
                        rank = idx
                        break
                if rank == 1:
                    r1 += 1
                if rank is not None and rank <= 3:
                    r3 += 1
                if rank is not None:
                    rr_sum += 1.0 / rank
                else:
                    failures.append(c["query"])
            total = len(cases)
            out = {
                "cases": total,
                "recall@1": round(r1 / total, 4),
                "recall@3": round(r3 / total, 4),
                "mrr": round(rr_sum / total, 4),
                "failures": failures,
            }
            print(json.dumps(out, indent=2))
            return 0 if not failures else 1
        finally:
            svc.close()


if __name__ == "__main__":
    raise SystemExit(main())
