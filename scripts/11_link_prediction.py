#!/usr/bin/env python3
"""
11_link_prediction.py — Train GraphSAGE on the entity/edge graph to predict missing links.

Loads entity + edge from Postgres into PyTorch-Geometric HeteroData. Trains GraphSAGE
(2 layers, 64 hidden) with negative sampling. Predicts missing edges between persons
where both entities have mention_count >= 5. For predictions with confidence >= 0.7
not already present in edge table: inserts with derivation='gnn_predicted'.

Logs top 50 predictions.
Idempotent: skips if gnn_predicted edges already exist for same src-dst pairs.
"""

import argparse
import os
import logging

import numpy as np
import psycopg2
import torch
import torch.nn.functional as F
from torch_geometric.data import HeteroData
from torch_geometric.nn import SAGEConv
from torch_geometric.transforms import ToUndirected

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("11_link_prediction")

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://epstein:epstein_local_dev_only@127.0.0.1:5432/epstein_files",
)
HIDDEN_DIM = 64
NUM_LAYERS = 2
EPOCHS = 50
LR = 0.01
MIN_MENTION_COUNT = 5
CONFIDENCE_THRESHOLD = 0.7


def get_device():
    if torch.cuda.is_available():
        log.info("CUDA available — using GPU")
        return torch.device("cuda")
    log.warning("CUDA not available — falling back to CPU")
    return torch.device("cpu")


def get_connection():
    return psycopg2.connect(DATABASE_URL)


def load_graph(cur):
    """Load entities and edges from Postgres. Returns HeteroData + index mappings."""
    cur.execute(
        """
        SELECT id, type, metadata->>'mention_count' as mc
        FROM entity
        ORDER BY id
        """
    )
    entities = cur.fetchall()

    entity_ids = []
    entity_types = []
    mention_counts = []
    id_to_idx = {}
    idx_to_id = {}

    for idx, (eid, etype, mc_str) in enumerate(entities):
        entity_ids.append(eid)
        entity_types.append(etype)
        mc = int(mc_str) if mc_str else 0
        mention_counts.append(mc)
        id_to_idx[str(eid)] = idx
        idx_to_id[idx] = str(eid)

    # Build homogeneous node features: one-hot type + mention count (normalized)
    type_set = sorted(set(entity_types))
    type_to_int = {t: i for i, t in enumerate(type_set)}

    num_nodes = len(entities)
    num_types = len(type_set)
    x = torch.zeros(num_nodes, num_types + 1)
    for i in range(num_nodes):
        x[i, type_to_int[entity_types[i]]] = 1.0
        mc = mention_counts[i]
        x[i, num_types] = min(mc / 100.0, 1.0)  # capped log-ish normalization

    # Load edges
    cur.execute("SELECT src, dst, edge_type, confidence FROM edge")
    edges = cur.fetchall()

    src_indices = []
    dst_indices = []
    for src, dst, etype, conf in edges:
        s_idx = id_to_idx.get(str(src))
        d_idx = id_to_idx.get(str(dst))
        if s_idx is not None and d_idx is not None:
            src_indices.append(s_idx)
            dst_indices.append(d_idx)

    edge_index = torch.tensor([src_indices, dst_indices], dtype=torch.long)

    data = HeteroData()
    data["entity"].x = x
    data["entity"].num_nodes = num_nodes
    if edge_index.size(1) > 0:
        data["entity", "connected_to", "entity"].edge_index = edge_index
    else:
        # Empty graph edge case
        data["entity", "connected_to", "entity"].edge_index = torch.zeros(2, 0, dtype=torch.long)

    # Convert to undirected for message passing
    data = ToUndirected()(data)

    return data, id_to_idx, idx_to_id, mention_counts


class GraphSAGEModel(torch.nn.Module):
    def __init__(self, in_channels, hidden_channels, out_channels, num_layers=2):
        super().__init__()
        self.convs = torch.nn.ModuleList()
        self.convs.append(SAGEConv(in_channels, hidden_channels))
        for _ in range(num_layers - 2):
            self.convs.append(SAGEConv(hidden_channels, hidden_channels))
        self.convs.append(SAGEConv(hidden_channels, out_channels))

    def forward(self, x, edge_index):
        for conv in self.convs:
            x = conv(x, edge_index)
            x = F.relu(x)
            x = F.dropout(x, p=0.1, training=self.training)
        return x


def decode(z, edge_index):
    """Inner product decoder for link prediction."""
    return (z[edge_index[0]] * z[edge_index[1]]).sum(dim=-1)


def negative_sampling(edge_index, num_nodes, num_neg_samples):
    """Generate random negative samples not in the edge set."""
    existing = set(
        (edge_index[0, i].item(), edge_index[1, i].item())
        for i in range(edge_index.size(1))
    )
    neg_src = []
    neg_dst = []
    while len(neg_src) < num_neg_samples:
        s = torch.randint(0, num_nodes, (num_neg_samples,)).tolist()
        d = torch.randint(0, num_nodes, (num_neg_samples,)).tolist()
        for si, di in zip(s, d):
            if si != di and (si, di) not in existing and (di, si) not in existing:
                neg_src.append(si)
                neg_dst.append(di)
                if len(neg_src) >= num_neg_samples:
                    break
    return torch.tensor([neg_src, neg_dst], dtype=torch.long)


def train_model(data, device, epochs=EPOCHS):
    """Train GraphSAGE for link prediction."""
    edge_type_key = None
    for key in data.edge_types:
        if "connected_to" in str(key) or "rev" in str(key):
            continue
        edge_type_key = key
        break

    # Use the first edge type (entity, connected_to, entity) or its reverse
    edge_types_list = list(data.edge_types)
    pos_key = None
    for key in edge_types_list:
        if "connected_to" in str(key):
            pos_key = key
            break
    if pos_key is None:
        pos_key = edge_types_list[0]

    edge_index = data[pos_key].edge_index.to(device)
    x = data["entity"].x.to(device)
    num_nodes = data["entity"].num_nodes

    in_dim = x.size(1)
    model = GraphSAGEModel(in_dim, HIDDEN_DIM, HIDDEN_DIM, NUM_LAYERS).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR)

    model.train()
    for epoch in range(epochs):
        optimizer.zero_grad()

        # Get undirected edge index for message passing
        msg_edge_index = edge_index
        z = model(x, msg_edge_index)

        # Positive edges
        pos_score = decode(z, edge_index)
        pos_labels = torch.ones(edge_index.size(1), device=device)

        # Negative sampling
        num_neg = min(edge_index.size(1), num_nodes * 2)
        neg_edge = negative_sampling(edge_index.cpu(), num_nodes, num_neg).to(device)
        neg_score = decode(z, neg_edge)
        neg_labels = torch.zeros(neg_edge.size(1), device=device)

        scores = torch.cat([pos_score, neg_score])
        labels = torch.cat([pos_labels, neg_labels])
        loss = F.binary_cross_entropy_with_logits(scores, labels)

        loss.backward()
        optimizer.step()

        if (epoch + 1) % 10 == 0:
            log.info(f"  Epoch {epoch+1}/{epochs} loss={loss.item():.4f}")

    model.eval()
    with torch.no_grad():
        z = model(x, msg_edge_index)
    return model, z


def predict_links(z, id_to_idx, idx_to_id, mention_counts, edge_index_np, cur, device,
                  min_mc=MIN_MENTION_COUNT, threshold=CONFIDENCE_THRESHOLD):
    """Predict links between eligible persons."""
    # Build set of existing edges (both directions)
    existing_edges = set()
    for i in range(edge_index_np.shape[1]):
        s, d = int(edge_index_np[0, i]), int(edge_index_np[1, i])
        existing_edges.add((s, d))
        existing_edges.add((d, s))

    # Also check DB for existing gnn_predicted edges
    cur.execute("SELECT src, dst FROM edge WHERE derivation = 'gnn_predicted'")
    for src, dst in cur.fetchall():
        s_idx = id_to_idx.get(str(src))
        d_idx = id_to_idx.get(str(dst))
        if s_idx is not None and d_idx is not None:
            existing_edges.add((s_idx, d_idx))
            existing_edges.add((d_idx, s_idx))

    # Eligible nodes: persons with mention_count >= min_mc
    eligible = [i for i, mc in enumerate(mention_counts) if mc >= min_mc]
    log.info(f"Eligible nodes (mention_count >= {min_mc}): {len(eligible)}")

    if len(eligible) < 2:
        return []

    # Score all eligible pairs
    predictions = []
    z_np = z.cpu().numpy()

    # Batch scoring for efficiency
    from itertools import combinations
    pairs = [(i, j) for i, j in combinations(eligible, 2) if (i, j) not in existing_edges]
    log.info(f"Eligible candidate pairs: {len(pairs)}")

    if not pairs:
        return []

    src_idx = torch.tensor([p[0] for p in pairs], device=z.device)
    dst_idx = torch.tensor([p[1] for p in pairs], device=z.device)

    with torch.no_grad():
        scores = torch.sigmoid((z[src_idx] * z[dst_idx]).sum(dim=-1))

    scores_np = scores.cpu().numpy()

    for (i, j), score in zip(pairs, scores_np):
        if score >= threshold:
            predictions.append((idx_to_id[i], idx_to_id[j], float(score)))

    predictions.sort(key=lambda x: -x[2])
    return predictions


def insert_predictions(cur, predictions, dry_run):
    """Insert predicted edges into the edge table."""
    count = 0
    for src_id, dst_id, confidence in predictions:
        if dry_run:
            log.info(f"[DRY RUN] Would insert edge: {src_id[:8]}... -> {dst_id[:8]}... conf={confidence:.3f}")
            count += 1
            continue
        cur.execute(
            """
            INSERT INTO edge (id, src, dst, edge_type, confidence, derivation, metadata)
            VALUES (gen_random_uuid(), %s, %s, 'associated_with', %s, 'gnn_predicted', '{}')
            ON CONFLICT DO NOTHING
            """,
            (src_id, dst_id, confidence),
        )
        count += 1
    return count


def main():
    ap = argparse.ArgumentParser(description="Predict missing links using GraphSAGE")
    ap.add_argument("--dry-run", action="store_true", help="Skip writes to DB")
    ap.add_argument("--epochs", type=int, default=EPOCHS, help="Training epochs")
    ap.add_argument("--threshold", type=float, default=CONFIDENCE_THRESHOLD,
                    help="Minimum confidence for predicted edges")
    ap.add_argument("--min-mention", type=int, default=MIN_MENTION_COUNT,
                    help="Minimum mention_count for eligible entities")
    args = ap.parse_args()

    device = get_device()
    conn = get_connection()
    cur = conn.cursor()

    # Check data availability
    cur.execute("SELECT count(*) FROM entity")
    n_entities = cur.fetchone()[0]
    cur.execute("SELECT count(*) FROM edge")
    n_edges = cur.fetchone()[0]
    log.info(f"Graph: {n_entities} entities, {n_edges} edges")

    if n_entities < 2 or n_edges < 1:
        log.info("Insufficient graph data — exiting")
        cur.close()
        conn.close()
        return

    data, id_to_idx, idx_to_id, mention_counts = load_graph(cur)
    log.info(f"Loaded {data['entity'].num_nodes} nodes, feature dim {data['entity'].x.size(1)}")

    edge_types = list(data.edge_types)
    edge_index_np = data[edge_types[0]].edge_index.numpy()
    log.info(f"Edge index: {edge_index_np.shape[1]} edges")

    log.info(f"Training GraphSAGE ({NUM_LAYERS} layers, {HIDDEN_DIM} hidden, {args.epochs} epochs)...")
    model, z = train_model(data, device, epochs=args.epochs)

    predictions = predict_links(
        z, id_to_idx, idx_to_id, mention_counts, edge_index_np, cur, device,
        min_mc=args.min_mention, threshold=args.threshold,
    )

    log.info(f"Predictions above threshold ({args.threshold}): {len(predictions)}")

    # Log top 50
    for src, dst, conf in predictions[:50]:
        log.info(f"  {conf:.3f}: {src[:8]}... -> {dst[:8]}...")

    inserted = insert_predictions(cur, predictions, args.dry_run)

    if not args.dry_run:
        conn.commit()
    log.info(f"Inserted: {inserted}")

    cur.close()
    conn.close()
    log.info("Done")


if __name__ == "__main__":
    main()
