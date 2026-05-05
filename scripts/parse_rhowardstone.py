#!/usr/bin/env python3
"""
parse_rhowardstone.py — ingest rhowardstone/Epstein-research-data into our canonical graph schema.

Input:  raw/github-mirrors/Epstein-research-data/
Output: processed/rhowardstone/
          - nodes.jsonl
          - edges.jsonl
          - persons_merged.jsonl (1614 unified persons)
          - image_catalog.jsonl  (38,955 captioned images)
          - reconstructed_pages.jsonl (39,588 redaction-recovered pages)
          - summary.json  (counts, dedupes, type distribution)

Maps rhowardstone fields to canonical schema. Tags everything with
source='rhowardstone/v5.1' + derivation='secondary_extraction' so downstream
treats these as starter data, not primary evidence.
"""

import json
import csv
import gzip
import uuid
import sys
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime

WB = Path("/home/user/RAID/Development/Projects/portfolio/00-WORKBENCH/epstein/epstein-graph")
SRC = WB / "raw/github-mirrors/Epstein-research-data"
OUT = WB / "processed/rhowardstone"
OUT.mkdir(parents=True, exist_ok=True)


def stable_id(prefix, raw_key):
    """Deterministic UUID from rhowardstone source+id so re-runs produce same IDs."""
    ns = uuid.UUID("6ba7b810-9dad-11d1-80b4-00c04fd430c8")
    u = uuid.uuid5(ns, f"rhowardstone:{prefix}:{raw_key}")
    return f"{prefix}:{u}"


def parse_metadata(meta_str):
    """rhowardstone stores metadata as JSON-string inside a field — unwrap."""
    if not meta_str or meta_str == "null":
        return {}
    if isinstance(meta_str, dict):
        return meta_str
    try:
        return json.loads(meta_str)
    except (json.JSONDecodeError, TypeError):
        return {"_raw": str(meta_str)}


def entity_type_map(rh_type):
    """rhowardstone entity_type → canonical type + prefix."""
    m = {
        "person": ("person", "p"),
        "shell_company": ("shell_company", "s"),
        "organization": ("organization", "o"),
        "property": ("location", "l"),
        "aircraft": ("aircraft", "a"),
        "location": ("location", "l"),
    }
    return m.get(rh_type, ("other", "x"))


def ingest_entities():
    nodes_path = OUT / "nodes.jsonl"
    entities_raw = json.load((SRC / "knowledge_graph_entities.json").open())
    type_counts = Counter()
    with nodes_path.open("w") as nf:
        for e in entities_raw:
            rh_type = e.get("entity_type", "person")
            canonical_type, prefix = entity_type_map(rh_type)
            meta = parse_metadata(e.get("metadata"))
            node = {
                "id": stable_id(prefix, f"entity:{e['id']}"),
                "type": canonical_type,
                "canonical_name": e.get("name"),
                "aliases": e.get("aliases") or [],
                "status": meta.get("legal_status"),
                "roles": [meta.get("occupation")] if meta.get("occupation") else [],
                "tags": {
                    "named_in_docs": True,
                    "accused": meta.get("legal_status") == "accused",
                    "convicted": meta.get("legal_status") == "convicted",
                    "perpetrator": meta.get("person_type") == "perpetrator",
                    "public_figure": bool(meta.get("public_figure")),
                },
                "mention_count": meta.get("ds10_mention_count") or meta.get("mention_count"),
                "sources": [f"github:rhowardstone/Epstein-research-data/{e['source_table']}#{e['source_id']}"],
                "evidence": [],
                "derivation": "secondary_extraction",
                "_raw_rhowardstone": {
                    "rh_entity_id": e["id"],
                    "rh_source_table": e.get("source_table"),
                    "rh_source_id": e.get("source_id"),
                    "rh_metadata": meta,
                },
            }
            type_counts[canonical_type] += 1
            nf.write(json.dumps(node) + "\n")
    print(f"entities ingested: {sum(type_counts.values())}")
    print(f"  type distribution: {dict(type_counts)}")
    return type_counts


def ingest_relationships():
    edges_path = OUT / "edges.jsonl"
    rels_raw = json.load((SRC / "knowledge_graph_relationships.json").open())
    type_counts = Counter()
    derivation_counts = Counter()
    with edges_path.open("w") as ef:
        for r in rels_raw:
            meta = parse_metadata(r.get("metadata"))
            orig_type = meta.get("original_type") or r.get("relationship_type")
            ev = []
            if meta.get("efta"):
                ev.append({
                    "doc_id": meta["efta"],
                    "source_system": "DOJ-EFTA",
                    "notes": meta.get("notes"),
                    "evidence_type": meta.get("evidence_type"),
                })
            edge = {
                "id": stable_id("r", f"rel:{r['id']}"),
                "source_id": stable_id("p", f"entity:{r['source_entity_id']}"),
                "target_id": stable_id("p", f"entity:{r['target_entity_id']}"),
                "edge_type": r.get("relationship_type"),
                "edge_subtype": orig_type,
                "weight": r.get("weight"),
                "date_first": r.get("date_first"),
                "date_last": r.get("date_last"),
                "evidence": ev,
                "confidence": 0.75 if meta.get("evidence_type") == "corroborated_testimony" else 0.60,
                "derivation": "secondary_extraction",
                "sources": [f"github:rhowardstone/Epstein-research-data/relationships#{r['id']}"],
                "notes": meta.get("notes"),
                "_raw_rhowardstone": {
                    "rh_rel_id": r["id"],
                    "rh_source_entity_id": r["source_entity_id"],
                    "rh_target_entity_id": r["target_entity_id"],
                    "rh_metadata": meta,
                },
            }
            type_counts[r.get("relationship_type", "unknown")] += 1
            derivation_counts[meta.get("evidence_type", "unspecified")] += 1
            ef.write(json.dumps(edge) + "\n")
    print(f"relationships ingested: {sum(type_counts.values())}")
    print(f"  top 15 types: {type_counts.most_common(15)}")
    print(f"  evidence types: {dict(derivation_counts)}")
    return type_counts, derivation_counts


def ingest_persons_registry():
    """1,614 person registry merged from 9 sources — capture unified name+alias+source."""
    out_path = OUT / "persons_merged.jsonl"
    persons_raw = json.load((SRC / "persons_registry.json").open())
    cat_counts = Counter()
    src_counts = Counter()
    with out_path.open("w") as f:
        for p in persons_raw if isinstance(persons_raw, list) else persons_raw.get("persons", []):
            cat_counts[p.get("category", "unknown")] += 1
            src_counts[p.get("source", "unknown")] += 1
            f.write(json.dumps(p) + "\n")
    total = sum(cat_counts.values())
    print(f"persons merged registry: {total}")
    print(f"  categories: {dict(cat_counts)}")
    print(f"  sources: {dict(src_counts)}")
    return total


def ingest_image_catalog():
    """38,955 captioned images (gzipped CSV)."""
    out_path = OUT / "image_catalog.jsonl"
    src_path = SRC / "image_catalog.csv.gz"
    count = 0
    with gzip.open(src_path, "rt") as gf, out_path.open("w") as of:
        reader = csv.DictReader(gf)
        for row in reader:
            of.write(json.dumps(row) + "\n")
            count += 1
    print(f"image catalog rows: {count}")
    return count


def ingest_reconstructed_pages():
    """39,588 pages where hidden text recovered from under redactions."""
    out_path = OUT / "reconstructed_pages.jsonl"
    src_path = SRC / "reconstructed_pages_high_interest.json.gz"
    count = 0
    with gzip.open(src_path, "rt") as gf, out_path.open("w") as of:
        data = json.load(gf)
        for page in data:
            of.write(json.dumps(page) + "\n")
            count += 1
    print(f"reconstructed pages: {count}")
    return count


def ingest_document_summaries():
    """519,438 per-doc redaction summaries — useful for doc trust scoring."""
    out_path = OUT / "document_summaries.jsonl"
    src_path = SRC / "document_summary.csv.gz"
    count = 0
    with gzip.open(src_path, "rt") as gf, out_path.open("w") as of:
        reader = csv.DictReader(gf)
        for row in reader:
            of.write(json.dumps(row) + "\n")
            count += 1
    print(f"document summaries: {count}")
    return count


def ingest_extracted_entities():
    """8,085 filtered entities (3,881 names / 2,238 phones / 1,489 amounts / 357 emails / 116 orgs)
    with EFTA document citations per entity. Schema is dict with per-kind lists."""
    out_path = OUT / "extracted_entities.jsonl"
    src = json.load((SRC / "extracted_entities_filtered.json").open())
    kind_counts = Counter()
    # Top-level keys are the entity kinds
    kinds = ["names", "organizations", "emails", "phones", "amounts"]
    with out_path.open("w") as f:
        for kind in kinds:
            items = src.get(kind, [])
            for e in items:
                entry = {
                    "kind": kind[:-1] if kind.endswith("s") else kind,  # name, organization, email, phone, amount
                    "value": e.get("entity_value"),
                    "entity_type": e.get("entity_type"),
                    "document_count": e.get("document_count"),
                    "efta_citations": e.get("efta_numbers", []),
                    "source": "rhowardstone:extracted_entities_filtered",
                }
                kind_counts[entry["kind"]] += 1
                f.write(json.dumps(entry) + "\n")
    print(f"extracted entities: {sum(kind_counts.values())}")
    print(f"  kinds: {dict(kind_counts)}")
    return kind_counts


def write_summary(entity_types, rel_types, evidence_types, persons_total, images, pages, docs, extracted_kinds):
    summary = {
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "source": "github:rhowardstone/Epstein-research-data",
        "canonical_schema": "docs/canonical-schema.md",
        "derivation": "secondary_extraction",
        "counts": {
            "entities": sum(entity_types.values()),
            "entities_by_type": dict(entity_types),
            "relationships": sum(rel_types.values()),
            "relationships_by_type": dict(rel_types.most_common(20)),
            "evidence_type_distribution": dict(evidence_types),
            "persons_registry_unified": persons_total,
            "images_cataloged": images,
            "reconstructed_redaction_pages": pages,
            "document_summaries": docs,
            "extracted_entities_filtered": sum(extracted_kinds.values()),
            "extracted_entity_kinds": dict(extracted_kinds),
        },
        "notes": [
            "All data tagged derivation=secondary_extraction.",
            "Primary evidence must be re-verified against raw corpus before publication.",
            "Confidence set to 0.75 for corroborated_testimony edges, 0.60 otherwise.",
        ],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    return summary


def main():
    print(f"== Parsing rhowardstone v5.1 into {OUT} ==")
    entity_types = ingest_entities()
    rel_types, evidence_types = ingest_relationships()
    persons_total = ingest_persons_registry()
    extracted_kinds = ingest_extracted_entities()
    images = ingest_image_catalog()
    pages = ingest_reconstructed_pages()
    docs = ingest_document_summaries()
    summary = write_summary(entity_types, rel_types, evidence_types, persons_total, images, pages, docs, extracted_kinds)
    print("\n== Summary ==")
    print(json.dumps(summary["counts"], indent=2))


if __name__ == "__main__":
    main()
