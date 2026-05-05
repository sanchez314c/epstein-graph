#!/usr/bin/env python3
"""
08_graph_build.py — merge rhowardstone pre-built graph + our NER/relation extraction
into a single canonical graph. Output: Neo4j import files + static JSON for web viz.

Inputs:
  processed/rhowardstone/nodes.jsonl       (606 curated)
  processed/rhowardstone/edges.jsonl       (2302 typed)
  processed/rhowardstone/persons_merged.jsonl  (1614 wider registry)
  processed/rhowardstone/extracted_entities.jsonl (8081 with EFTA citations)
  processed/ner/**/*.ner.jsonl             (our NER output — fills in after corpus ingested)
  processed/relations/**/*.rel.jsonl       (our relation extraction)

Outputs:
  graph/nodes.csv                (Neo4j import: id,label,canonical_name,type,tags,mention_count,...)
  graph/edges.csv                (Neo4j import: source_id,target_id,edge_type,weight,confidence,...)
  graph/nodes.json               (static site bundle)
  graph/edges.json               (static site bundle)
  graph/summary.json             (dedupe stats, conflict rate)

Canonical fields in nodes.jsonl will take precedence over our NER when conflicts arise
for the 606 curated entities. For entities discovered ONLY by our NER, we add them
with derivation='ner_discovery' and confidence based on mention count + context.

Merging rules:
  - Match persons by canonical_name + first-letter-last-name hash
  - Conflicts logged to graph/conflicts.jsonl for human review
  - Evidence-count merging: union citations, max confidence
  - Edge deduplication by (source_id, target_id, edge_type) tuple; weights summed
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
from collections import defaultdict, Counter
from datetime import datetime

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
OUT = WB / "graph"
OUT.mkdir(parents=True, exist_ok=True)


def canonical_person_key(name):
    """Lowercase, strip punctuation, collapse whitespace. For exact-match first pass."""
    import re
    n = re.sub(r"[^\w\s]", " ", (name or "").lower())
    return re.sub(r"\s+", " ", n).strip()


def load_rhowardstone_nodes():
    nodes = {}
    for line in open(WB / "processed/rhowardstone/nodes.jsonl"):
        n = json.loads(line)
        nodes[n["id"]] = n
    return nodes


def load_rhowardstone_edges():
    edges = []
    for line in open(WB / "processed/rhowardstone/edges.jsonl"):
        edges.append(json.loads(line))
    return edges


def load_persons_registry():
    persons = []
    for line in open(WB / "processed/rhowardstone/persons_merged.jsonl"):
        persons.append(json.loads(line))
    return persons


def load_extracted_entities():
    ents = []
    p = WB / "processed/rhowardstone/extracted_entities.jsonl"
    if not p.exists():
        return ents
    for line in open(p):
        ents.append(json.loads(line))
    return ents


def load_our_ner():
    """Count person/org mentions from our NER output (fills in after corpus runs)."""
    counts = defaultdict(lambda: {"count": 0, "doc_ids": set(), "pages": set(), "labels": Counter()})
    for f in (WB / "processed/ner").rglob("*.ner.jsonl"):
        for line in f.open():
            rec = json.loads(line)
            if rec["ent_label"] not in ("PERSON", "ORG", "GPE", "LOC"):
                continue
            key = canonical_person_key(rec["ent_text"])
            if not key:
                continue
            counts[key]["count"] += 1
            counts[key]["doc_ids"].add(rec["doc_id"])
            counts[key]["pages"].add((rec["doc_id"], rec["page_number"]))
            counts[key]["labels"][rec["ent_label"]] += 1
    for k, v in counts.items():
        v["doc_ids"] = list(v["doc_ids"])
        v["pages"] = [[d, p] for d, p in v["pages"]]
        v["labels"] = dict(v["labels"])
    return counts


def merge_nodes(rh_nodes, persons_registry, ner_counts):
    """Start w/ rhowardstone's 606 curated + 1,614 registry, enrich with our NER."""
    merged = dict(rh_nodes)
    name_index = {}
    for nid, n in rh_nodes.items():
        name_index[canonical_person_key(n["canonical_name"])] = nid
        for alias in (n.get("aliases") or []):
            name_index.setdefault(canonical_person_key(alias), nid)

    conflicts = []

    # Incorporate persons registry (expand aliases on existing nodes, create new if unmatched)
    for p in persons_registry:
        key = canonical_person_key(p["name"])
        if key in name_index:
            nid = name_index[key]
            # merge aliases
            existing = merged[nid]
            existing_aliases = set(existing.get("aliases") or [])
            for a in (p.get("aliases") or []) + p.get("search_terms", []):
                if canonical_person_key(a) and a != existing["canonical_name"]:
                    existing_aliases.add(a)
            existing["aliases"] = sorted(existing_aliases)
            existing["sources"] = list(set(existing.get("sources", []) + p.get("sources", [])))
        else:
            # new node from registry
            nid = f"p:registry:{key.replace(' ', '-')}"
            merged[nid] = {
                "id": nid,
                "type": "person",
                "canonical_name": p["name"],
                "aliases": p.get("aliases") or [],
                "tags": {
                    "named_in_docs": True,
                    "accused": False,
                    "convicted": False,
                    "perpetrator": False,
                    "public_figure": p.get("category") in ("political", "business", "academic"),
                },
                "sources": p.get("sources", []),
                "evidence": [],
                "derivation": "persons_registry",
                "category_rhowardstone": p.get("category"),
            }
            name_index[key] = nid

    # Incorporate our NER counts
    for key, data in ner_counts.items():
        if key in name_index:
            nid = name_index[key]
            merged[nid]["our_ner_mention_count"] = data["count"]
            merged[nid]["our_ner_doc_count"] = len(data["doc_ids"])
        else:
            # NER-discovered, not in rhowardstone
            nid = f"p:ner:{key.replace(' ', '-')}"
            top_label = max(data["labels"], key=data["labels"].get)
            canonical_type = {"PERSON": "person", "ORG": "organization", "GPE": "location", "LOC": "location"}.get(top_label, "person")
            merged[nid] = {
                "id": nid,
                "type": canonical_type,
                "canonical_name": key.title(),
                "aliases": [],
                "tags": {"named_in_docs": True, "accused": False, "convicted": False},
                "sources": [],
                "evidence": [],
                "our_ner_mention_count": data["count"],
                "our_ner_doc_count": len(data["doc_ids"]),
                "derivation": "ner_discovery",
                "confidence": min(0.95, 0.45 + 0.05 * min(10, data["count"])),
            }
            name_index[key] = nid

    return merged, name_index, conflicts


def merge_edges(rh_edges, nodes):
    """Dedup rhowardstone edges and carry forward. Future: merge with our relation extraction."""
    edge_map = {}
    for e in rh_edges:
        key = (e["source_id"], e["target_id"], e.get("edge_type"))
        if key in edge_map:
            existing = edge_map[key]
            existing["weight"] = (existing.get("weight", 0) or 0) + (e.get("weight", 0) or 0)
            existing["evidence"].extend(e.get("evidence", []))
        else:
            edge_map[key] = dict(e)
    return list(edge_map.values())


def write_neo4j_csvs(nodes, edges):
    with (OUT / "nodes.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id:ID", ":LABEL", "canonical_name", "type", "aliases", "status",
                    "mention_count:int", "our_ner_mention_count:int", "derivation", "sources"])
        for n in nodes.values():
            w.writerow([
                n["id"],
                n["type"].capitalize(),
                n.get("canonical_name", ""),
                n.get("type", ""),
                "|".join(n.get("aliases") or []),
                n.get("status") or "",
                n.get("mention_count") or 0,
                n.get("our_ner_mention_count") or 0,
                n.get("derivation", ""),
                "|".join(n.get("sources") or [])[:500],
            ])

    with (OUT / "edges.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow([":START_ID", ":END_ID", ":TYPE", "weight:int", "confidence:float",
                    "derivation", "date_first", "date_last", "notes"])
        for e in edges:
            w.writerow([
                e["source_id"],
                e["target_id"],
                (e.get("edge_type") or "RELATED").upper(),
                e.get("weight") or 0,
                e.get("confidence") or 0.5,
                e.get("derivation", ""),
                e.get("date_first") or "",
                e.get("date_last") or "",
                (e.get("notes") or "")[:500],
            ])


def write_static_json(nodes, edges):
    # Trim heavy fields for browser payload
    trimmed_nodes = []
    for n in nodes.values():
        trimmed_nodes.append({
            "id": n["id"],
            "n": n.get("canonical_name"),
            "t": n["type"],
            "a": n.get("aliases") or [],
            "tg": [k for k, v in (n.get("tags") or {}).items() if v],
            "mc": n.get("mention_count") or 0,
            "nc": n.get("our_ner_mention_count") or 0,
            "d": n.get("derivation", ""),
        })
    trimmed_edges = []
    for e in edges:
        trimmed_edges.append({
            "s": e["source_id"],
            "t": e["target_id"],
            "r": e.get("edge_type"),
            "w": e.get("weight") or 0,
            "c": round(e.get("confidence") or 0.5, 2),
            "df": e.get("date_first"),
            "dl": e.get("date_last"),
        })
    (OUT / "nodes.json").write_text(json.dumps(trimmed_nodes))
    (OUT / "edges.json").write_text(json.dumps(trimmed_edges))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-ner", action="store_true", help="skip our-NER merge (not yet available)")
    args = ap.parse_args()

    rh_nodes = load_rhowardstone_nodes()
    rh_edges = load_rhowardstone_edges()
    persons = load_persons_registry()
    ner_counts = {} if args.skip_ner else load_our_ner()

    print(f"rhowardstone nodes: {len(rh_nodes)}")
    print(f"rhowardstone edges: {len(rh_edges)}")
    print(f"persons registry: {len(persons)}")
    print(f"our NER entities: {len(ner_counts)}")

    nodes, name_index, conflicts = merge_nodes(rh_nodes, persons, ner_counts)
    edges = merge_edges(rh_edges, nodes)

    print(f"merged nodes: {len(nodes)}")
    print(f"merged edges: {len(edges)}")
    print(f"merge conflicts (for review): {len(conflicts)}")

    write_neo4j_csvs(nodes, edges)
    write_static_json(nodes, edges)

    summary = {
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "counts": {
            "nodes": len(nodes),
            "edges": len(edges),
            "nodes_by_type": dict(Counter(n["type"] for n in nodes.values())),
            "nodes_by_derivation": dict(Counter(n.get("derivation", "unknown") for n in nodes.values())),
            "edges_by_type": dict(Counter(e.get("edge_type", "unknown") for e in edges).most_common(20)),
        },
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
