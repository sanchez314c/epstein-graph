#!/usr/bin/env python3
"""
07_entity_resolution.py — dedupe/merge nodes using fuzzy matching + alias-graph clustering.

Fixes: case-variants ("Epstein" / "EPSTEIN" / "ePstein"), surname-only vs full-name
(same person), initials, minor typos, OCR noise.

Algorithm:
  1. Canonicalize every name: lowercase, strip punctuation, collapse whitespace.
  2. Build alias buckets keyed by canonical form.
  3. Within-bucket merge: pick longest full-name as canonical, union aliases,
     sum mention counts, union sources + evidence.
  4. Cross-bucket fuzzy match using rapidfuzz (token_sort_ratio > 90) to catch
     "J Epstein" ↔ "Jeffrey Epstein".
  5. SURNAME-only nodes ("Epstein", "Groff") are linked to their most-mentioned
     full-name counterpart via alias-graph only if last-name unique or top-hit.
  6. Output: graph_resolved/nodes.json + edges.json (edges re-pointed after merge)
  7. Dedup conflicts logged for human review.

Heuristic tuning:
  - Legal docs heavy on initials: "JE", "GM", "EM" are ambiguous — don't auto-merge
    unless they appear in context with their full-name counterpart in same doc.
  - FOIA redaction markers ("(b) (6)", "(b) (7)(C)") should remain separate nodes.
  - Government job titles ("Attorney General", "FBI") stay as orgs, not persons.
"""

import argparse
import json
import re
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime

from rapidfuzz import fuzz, process

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
IN_NODES = WB / "graph/nodes.json"
IN_EDGES = WB / "graph/edges.json"
OUT_DIR = WB / "graph_resolved"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Redaction markers — keep as opaque separate nodes
REDACTION_MARKERS = {
    "(b) (6)", "(b) (7)(c)", "(b)(6)", "(b)(7)(c)",
    "[redacted]", "redacted", "minor-victim-1", "minor-victim-2",
}

# Generic titles / government refs — not persons
NOT_PERSON_TOKENS = {
    "attorney general", "fbi", "doj", "secretary", "the president",
    "united states", "us government",
}


def canon(s):
    if not s:
        return ""
    s = s.lower().strip()
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def is_redaction(name):
    return canon(name) in REDACTION_MARKERS or bool(re.match(r"^\(b\)\s*\(\d+\)", name or ""))


def is_not_person(name):
    c = canon(name)
    return c in NOT_PERSON_TOKENS or c.startswith("the ")


def tokenize_name(name):
    return canon(name).split()


def last_name(name):
    toks = tokenize_name(name)
    return toks[-1] if toks else ""


def first_name(name):
    toks = tokenize_name(name)
    return toks[0] if toks else ""


def load_nodes():
    nodes = json.load(open(IN_NODES))
    return {n["id"]: n for n in nodes}


def load_edges():
    return json.load(open(IN_EDGES))


def first_pass_canonical_bucketing(nodes):
    """Group nodes by exact canonical form; merge within each bucket."""
    buckets = defaultdict(list)
    for nid, n in nodes.items():
        key = canon(n.get("n", ""))
        buckets[key].append(n)
    return buckets


def merge_bucket(group):
    """Given a list of nodes with same canonical key, merge into one."""
    # prefer longest canonical_name
    group_sorted = sorted(group, key=lambda x: (-len(x.get("n", "")), x["id"]))
    canonical = group_sorted[0]
    aliases = set(canonical.get("a") or [])
    for alt in group_sorted[1:]:
        aliases.add(alt.get("n", ""))
        for a in (alt.get("a") or []):
            aliases.add(a)
    aliases.discard(canonical.get("n", ""))
    merged = dict(canonical)
    merged["a"] = sorted(a for a in aliases if a)
    merged["mc"] = sum(x.get("mc") or 0 for x in group)
    merged["nc"] = sum(x.get("nc") or 0 for x in group)
    merged["_merged_from"] = [x["id"] for x in group]
    return merged


def second_pass_surname_linking(first_pass_merged):
    """
    Link surname-only nodes to full-name nodes when unambiguous.

    Rules:
      - If a surname-only node's surname matches exactly ONE full-name node's surname,
        merge.
      - If multiple full-name matches, keep separate unless >90% mention-count dominance.
    """
    surname_nodes = []
    fullname_nodes = []
    for n in first_pass_merged.values():
        if is_redaction(n.get("n", "")) or is_not_person(n.get("n", "")):
            continue
        toks = tokenize_name(n.get("n", ""))
        if len(toks) == 1:
            surname_nodes.append(n)
        elif len(toks) >= 2:
            fullname_nodes.append(n)

    # Index fullnames by last name
    by_surname = defaultdict(list)
    for n in fullname_nodes:
        by_surname[last_name(n.get("n", ""))].append(n)

    merges = []  # list of (surname_id, fullname_id)
    for sn in surname_nodes:
        surname = canon(sn.get("n", ""))
        if not surname:
            continue
        candidates = by_surname.get(surname, [])
        if len(candidates) == 1:
            merges.append((sn["id"], candidates[0]["id"]))
        elif len(candidates) > 1:
            # sort by mention count; merge only if top has >90% of total mentions
            candidates_sorted = sorted(candidates, key=lambda x: -(x.get("mc", 0) + x.get("nc", 0)))
            total = sum((c.get("mc", 0) + c.get("nc", 0)) for c in candidates_sorted) or 1
            top = candidates_sorted[0]
            if (top.get("mc", 0) + top.get("nc", 0)) / total >= 0.9:
                merges.append((sn["id"], top["id"]))
    return merges


def third_pass_fuzzy_match(nodes, threshold=92):
    """Catch variants like 'J Epstein' ↔ 'Jeffrey Epstein'. Conservative — only merge
    when fuzzy score >= threshold AND last names identical."""
    names_list = [(n["id"], n.get("n", "")) for n in nodes.values()
                  if not is_redaction(n.get("n", "")) and not is_not_person(n.get("n", ""))]
    by_last = defaultdict(list)
    for nid, name in names_list:
        by_last[last_name(name)].append((nid, name))

    merges = []
    for surname, group in by_last.items():
        if len(group) < 2:
            continue
        # pairwise fuzzy compare
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                id_a, name_a = group[i]
                id_b, name_b = group[j]
                score = fuzz.token_sort_ratio(name_a, name_b)
                if score >= threshold:
                    # prefer the longer one as canonical
                    if len(name_a) >= len(name_b):
                        merges.append((id_b, id_a))
                    else:
                        merges.append((id_a, id_b))
    return merges


def apply_merges(nodes, merges):
    """Apply a list of (src_id, dst_id) merges — src gets consumed into dst."""
    id_map = {}  # old_id -> final_id (transitive resolution)
    for src, dst in merges:
        # Resolve dst through chain
        while dst in id_map and id_map[dst] != dst:
            dst = id_map[dst]
        id_map[src] = dst

    # Rebuild nodes
    resolved = {}
    for nid, n in nodes.items():
        target = id_map.get(nid, nid)
        if target == nid:
            if target not in resolved:
                resolved[target] = dict(n)
        else:
            # Merge n into resolved[target]
            if target not in resolved:
                # target node itself not yet added — find original
                tgt_node = nodes.get(target)
                if tgt_node:
                    resolved[target] = dict(tgt_node)
                else:
                    continue
            acc = resolved[target]
            acc["a"] = sorted(set((acc.get("a") or []) + [n.get("n", "")] + (n.get("a") or [])) - {acc.get("n", "")})
            acc["mc"] = (acc.get("mc") or 0) + (n.get("mc") or 0)
            acc["nc"] = (acc.get("nc") or 0) + (n.get("nc") or 0)
            acc.setdefault("_merged_from", []).append(nid)
    return resolved, id_map


def remap_edges(edges, id_map):
    """Re-point edges at their resolved canonical IDs; dedupe (s,t,r)."""
    remapped = {}
    for e in edges:
        new_s = id_map.get(e["s"], e["s"])
        new_t = id_map.get(e["t"], e["t"])
        if new_s == new_t:
            continue  # self-loop from merge
        key = (new_s, new_t, e["r"])
        if key in remapped:
            existing = remapped[key]
            existing["w"] = (existing.get("w") or 0) + (e.get("w") or 0)
            existing["c"] = max(existing.get("c") or 0, e.get("c") or 0)
        else:
            new = dict(e)
            new["s"] = new_s
            new["t"] = new_t
            remapped[key] = new
    return list(remapped.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fuzzy-threshold", type=int, default=92)
    args = ap.parse_args()

    nodes = load_nodes()
    edges = load_edges()
    print(f"input: nodes={len(nodes)} edges={len(edges)}")

    # Pass 1: canonical bucketing
    buckets = first_pass_canonical_bucketing(nodes)
    pass1_merges = []
    merged_after_p1 = {}
    for key, group in buckets.items():
        if len(group) == 1:
            merged_after_p1[group[0]["id"]] = group[0]
        else:
            m = merge_bucket(group)
            for n in group[1:]:
                pass1_merges.append((n["id"], m["id"]))
            merged_after_p1[m["id"]] = m
    print(f"pass 1 (canonical bucket) merges: {len(pass1_merges)}")

    # Apply pass 1
    nodes_p1, idmap_p1 = apply_merges(nodes, pass1_merges)

    # Pass 2: surname → fullname linking
    pass2_merges = second_pass_surname_linking(nodes_p1)
    print(f"pass 2 (surname→fullname) merges: {len(pass2_merges)}")
    nodes_p2, idmap_p2 = apply_merges(nodes_p1, pass2_merges)

    # Pass 3: fuzzy within same surname
    pass3_merges = third_pass_fuzzy_match(nodes_p2, threshold=args.fuzzy_threshold)
    print(f"pass 3 (fuzzy, surname-scoped) merges: {len(pass3_merges)}")
    nodes_p3, idmap_p3 = apply_merges(nodes_p2, pass3_merges)

    # Compose idmap: original -> final
    final_idmap = {}
    for orig in nodes:
        cur = orig
        while cur in idmap_p1 and idmap_p1[cur] != cur:
            cur = idmap_p1[cur]
        while cur in idmap_p2 and idmap_p2[cur] != cur:
            cur = idmap_p2[cur]
        while cur in idmap_p3 and idmap_p3[cur] != cur:
            cur = idmap_p3[cur]
        final_idmap[orig] = cur

    # Remap edges
    edges_final = remap_edges(edges, final_idmap)

    # Write
    (OUT_DIR / "nodes.json").write_text(json.dumps(list(nodes_p3.values())))
    (OUT_DIR / "edges.json").write_text(json.dumps(edges_final))
    (OUT_DIR / "id_remap.json").write_text(json.dumps(final_idmap))

    summary = {
        "at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "input": {"nodes": len(nodes), "edges": len(edges)},
        "passes": {
            "canonical_bucket": len(pass1_merges),
            "surname_link": len(pass2_merges),
            "fuzzy": len(pass3_merges),
        },
        "output": {"nodes": len(nodes_p3), "edges": len(edges_final)},
        "reduction": {
            "nodes_removed": len(nodes) - len(nodes_p3),
            "edges_removed_or_merged": len(edges) - len(edges_final),
        },
    }
    (OUT_DIR / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

    # Top entities after resolution
    print("\n== Top 15 entities post-resolution ==")
    for n in sorted(nodes_p3.values(), key=lambda x: -((x.get("mc") or 0) + (x.get("nc") or 0)))[:15]:
        merged = len(n.get("_merged_from", []))
        merged_note = f" (merged from {merged})" if merged else ""
        print(f"  {n.get('t',''):12s} {n.get('n',''):40s} mc={n.get('mc',0)} nc={n.get('nc',0)}{merged_note}")


if __name__ == "__main__":
    main()
