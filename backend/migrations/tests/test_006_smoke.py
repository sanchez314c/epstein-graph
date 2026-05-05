"""Smoke test for 006_ingest_claims.py.

Runs the script with --dry-run --limit 1000 and asserts:
  - exit code 0
  - stderr reports nonzero triples processed
  - stderr reports nonzero resolved triples
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
SCRIPT = ROOT / "backend/migrations/006_ingest_claims.py"
PYTHON = ROOT / "app_env/bin/python"


def test_dry_run_limit_1000():
    result = subprocess.run(
        [str(PYTHON), str(SCRIPT), "--dry-run", "--limit", "1000"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, (
        f"Script exited with {result.returncode}\n"
        f"STDOUT:\n{result.stdout}\n"
        f"STDERR:\n{result.stderr}"
    )

    stderr = result.stderr
    print(stderr, file=sys.stderr)  # surface in pytest -v

    # Extract processed count from PROTOCOL COMPLETE summary line
    match_proc = re.search(r"processed=(\d+)", stderr)
    assert match_proc is not None, f"No 'processed=N' found in stderr:\n{stderr}"
    processed = int(match_proc.group(1))
    assert processed > 0, f"Expected processed > 0, got {processed}"

    # Extract resolved count
    # Summary line: "resolved=N unresolved=M"
    match_res = re.search(r"resolved=(\d+)", stderr)
    assert match_res is not None, f"No 'resolved=N' found in stderr:\n{stderr}"
    resolved = int(match_res.group(1))
    assert resolved > 0, (
        f"Expected resolved > 0, got {resolved}. "
        "Entity name map may be empty or triples unresolvable."
    )
