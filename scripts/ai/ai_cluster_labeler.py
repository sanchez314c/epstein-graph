"""Cluster labeler: label communities with meaningful names via Claude.

Reads community rows, fetches top-20 members + dominant edge types,
asks Claude for label + description. Updates community.label and description.
"""

from __future__ import annotations
import os

import hashlib
import json
import logging
import sys
from collections import Counter

from .claude_client import call_claude_structured
from .db import (
    fetch_communities,
    fetch_entity_edges,
    fetch_entity_names,
    get_conn,
)
from ._prompts import CLUSTER_SYSTEM, CLUSTER_USER_TEMPLATE, CLUSTER_TOOL

log = logging.getLogger(__name__)

MODEL = os.environ.get("LLM_MODEL", "glm-5.1")
MEMBER_LIMIT = 20


def _make_prompt_hash(community_id: int, member_ids: list[str]) -> str:
    payload = json.dumps({"community_id": community_id, "members": sorted(member_ids)}, sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()


def label_one(community: dict) -> bool:
    """Label a single community. Returns True if labeled."""
    community_id = community["id"]
    members = community["members"] or []
    if not members:
        log.info("Community %d has no members, skipping", community_id)
        return False

    conn = get_conn()
    with conn, conn.cursor() as cur:
        member_strs = [str(m) for m in members[:MEMBER_LIMIT]]
        name_map = fetch_entity_names(cur, member_strs)

        # Already labeled?
        if community.get("label"):
            log.info("Community %d already labeled: %s", community_id, community["label"])
            return False

        # Collect edge types for members
        edge_type_counts: Counter[str] = Counter()
        member_list_lines = []
        for mid in member_strs:
            name = name_map.get(mid, mid)
            member_list_lines.append(f"  - {name} (ID: {mid})")
            edges = fetch_entity_edges(cur, mid, limit=10)
            for e in edges:
                edge_type_counts[e["edge_type"]] += 1

        edge_types_text = "\n".join(
            f"  {et}: {count} connections"
            for et, count in edge_type_counts.most_common(10)
        )
        member_list = "\n".join(member_list_lines)

        user_prompt = CLUSTER_USER_TEMPLATE.format(
            member_list=member_list,
            edge_types=edge_types_text,
        )

        result = call_claude_structured(
            CLUSTER_SYSTEM,
            user_prompt,
            tool_def=CLUSTER_TOOL,
            temperature=0.3,
            model=MODEL,
        )

        label = result["label"]
        description = result["description"]

        cur.execute(
            "UPDATE community SET label = %s, description = %s WHERE id = %s",
            (label, description, community_id),
        )
        conn.commit()
        log.info("Community %d labeled: %s", community_id, label)
        return True


def run_all() -> int:
    """Label all communities. Returns count of newly labeled."""
    conn = get_conn()
    with conn, conn.cursor() as cur:
        communities = fetch_communities(cur)

    if not communities:
        log.info("No communities to label")
        return 0

    log.info("Cluster labeling: %d communities to process", len(communities))
    count = 0
    for c in communities:
        try:
            if label_one(c):
                count += 1
        except Exception as exc:
            log.error("Failed to label community %d: %s", c["id"], exc)

    log.info("Cluster labeling complete: %d newly labeled", count)
    return count


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    run_all()
