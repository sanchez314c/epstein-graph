"""Orchestrator: runs all applicable AI passes in order, skipping those with no input data."""

from __future__ import annotations

import logging
import sys

from .db import get_conn, close_conn

log = logging.getLogger(__name__)


def run_all(*, limit: int | None = None) -> dict[str, int]:
    """Run all AI passes in dependency order. Returns {pass_name: rows_processed}.

    Heavy passes (narrative, gap, financial) default to top-100 entities by edge count
    to stay within Z.AI rate limits. Role inference is already scoped to persons (~100).
    """
    heavy_limit = limit or 100
    results: dict[str, int] = {}
    conn = get_conn()

    try:
        # 1. Role inference — needs entity + edge data
        log.info("=" * 60)
        log.info("PASS 1: Role inference")
        log.info("=" * 60)
        from .ai_role_inference import run_all as run_role
        results["role"] = run_role(limit=limit)
        log.info("Role inference: %d new classifications", results["role"])

        # 2. Narrative generation — needs entity + edge data
        log.info("=" * 60)
        log.info("PASS 2: Narrative generation (limit=%d)", heavy_limit)
        log.info("=" * 60)
        from .ai_narrative_generator import run_all as run_narrative
        results["narrative"] = run_narrative(limit=heavy_limit)
        log.info("Narrative generation: %d new narratives", results["narrative"])

        # 3. Gap detection — needs entity + edge data with dates
        log.info("=" * 60)
        log.info("PASS 3: Gap detection (limit=%d)", heavy_limit)
        log.info("=" * 60)
        from .ai_gap_detector import run_all as run_gaps
        results["gap"] = run_gaps(limit=heavy_limit)
        log.info("Gap detection: %d new gap analyses", results["gap"])

        # 4. Financial flow — needs payment edges
        log.info("=" * 60)
        log.info("PASS 4: Financial flow analysis (limit=%d)", heavy_limit)
        log.info("=" * 60)
        from .ai_financial_flow import run_all as run_financial
        results["financial_flow"] = run_financial(limit=heavy_limit)
        log.info("Financial flow: %d new analyses", results["financial_flow"])

        # 5. Contradiction synthesis — needs contradiction rows (pipeline script 10)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM contradiction")
            contradiction_count = cur.fetchone()[0]
        if contradiction_count > 0:
            log.info("=" * 60)
            log.info("PASS 5: Contradiction synthesis (%d contradictions)", contradiction_count)
            log.info("=" * 60)
            from .ai_contradiction_synth import run_all as run_contradictions
            results["contradiction"] = run_contradictions()
        else:
            log.info("PASS 5: Skipping contradiction synthesis (0 rows in table)")

        # 6. Cluster labeling — needs community rows (pipeline script 12)
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM community")
            community_count = cur.fetchone()[0]
        if community_count > 0:
            log.info("=" * 60)
            log.info("PASS 6: Cluster labeling (%d communities)", community_count)
            log.info("=" * 60)
            from .ai_cluster_labeler import run_all as run_clusters
            results["cluster"] = run_clusters()
        else:
            log.info("PASS 6: Skipping cluster labeling (0 rows in table)")

        # 7. Event summarization — needs event rows
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM event")
            event_count = cur.fetchone()[0]
        if event_count > 0:
            log.info("=" * 60)
            log.info("PASS 7: Event summarization (%d events)", event_count)
            log.info("=" * 60)
            from .ai_event_summarizer import run_all as run_events
            results["event_summary"] = run_events()
        else:
            log.info("PASS 7: Skipping event summarization (0 rows in table)")

    finally:
        close_conn()

    log.info("=" * 60)
    log.info("ALL PASSES COMPLETE")
    log.info("=" * 60)
    for name, count in results.items():
        log.info("  %s: %d", name, count)

    return results


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    results = run_all(limit=limit)
    print("\nResults:", results)
