"""Smoke test for 005_ingest_chunks_documents.py.

Runs the migration script in --dry-run --limit 100 mode via subprocess,
asserts it exits cleanly, and verifies it reports at least 1 unique document
and at least 100 chunks across those 100 files.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
PYTHON = str(REPO_ROOT / "app_env" / "bin" / "python")
SCRIPT = str(REPO_ROOT / "backend" / "migrations" / "005_ingest_chunks_documents.py")


def run_dry_limit(n: int = 100) -> subprocess.CompletedProcess:
    return subprocess.run(
        [PYTHON, SCRIPT, "--dry-run", "--limit", str(n)],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
    )


def parse_kv(stdout: str) -> dict[str, int]:
    """Parse key=value lines from script stdout into {key: int}."""
    result: dict[str, int] = {}
    for line in stdout.splitlines():
        line = line.strip()
        if "=" in line:
            key, _, val = line.partition("=")
            try:
                result[key.strip()] = int(val.strip())
            except ValueError:
                pass
    return result


class TestDryRunLimit100:
    def test_exits_zero(self):
        proc = run_dry_limit(100)
        assert proc.returncode == 0, (
            f"Script exited with code {proc.returncode}.\n"
            f"STDOUT:\n{proc.stdout}\n"
            f"STDERR:\n{proc.stderr}"
        )

    def test_reports_at_least_one_unique_doc(self):
        proc = run_dry_limit(100)
        assert proc.returncode == 0, proc.stderr
        kv = parse_kv(proc.stdout)
        unique_docs = kv.get("unique_docs", 0)
        assert unique_docs >= 1, (
            f"Expected at least 1 unique doc, got {unique_docs}.\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    def test_reports_at_least_100_chunks(self):
        proc = run_dry_limit(100)
        assert proc.returncode == 0, proc.stderr
        kv = parse_kv(proc.stdout)
        approx_chunks = kv.get("approx_chunks", 0)
        assert approx_chunks >= 100, (
            f"Expected >=100 chunks across 100 files, got {approx_chunks}.\n"
            f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
        )

    def test_stdout_contains_expected_keys(self):
        """Verify the script emits the machine-readable lines the smoke test parses."""
        proc = run_dry_limit(100)
        assert proc.returncode == 0, proc.stderr
        assert "unique_docs=" in proc.stdout, "Missing 'unique_docs=' in stdout"
        assert "approx_chunks=" in proc.stdout, "Missing 'approx_chunks=' in stdout"
        assert "files_scanned=" in proc.stdout, "Missing 'files_scanned=' in stdout"
