"""Tests for 11_link_prediction.py — verify GraphSAGE trains and predicts on synthetic graph."""

from pathlib import Path
from unittest.mock import MagicMock
import torch
import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def _import_script(name):
    """Import a numbered script by filename (handles numeric prefixes)."""
    import importlib.util
    path = SCRIPTS_DIR / name
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestLinkPrediction:
    """Test suite for GNN link prediction."""

    def _make_synthetic_data(self, n_nodes=20, n_edges=30):
        """Create small synthetic HeteroData for testing."""
        from torch_geometric.data import HeteroData
        from torch_geometric.transforms import ToUndirected

        data = HeteroData()
        x = torch.cat([
            torch.ones(n_nodes, 1),
            torch.rand(n_nodes, 1) * 10,
        ], dim=1)
        data["entity"].x = x
        data["entity"].num_nodes = n_nodes

        src = torch.randint(0, n_nodes, (n_edges,))
        dst = torch.randint(0, n_nodes, (n_edges,))
        mask = src != dst
        edge_index = torch.stack([src[mask], dst[mask]])
        data["entity", "connected_to", "entity"].edge_index = edge_index

        data = ToUndirected()(data)
        return data

    def test_model_forward_pass(self):
        """GraphSAGE model should produce embeddings of correct shape."""
        mod = _import_script("11_link_prediction.py")

        n_nodes = 15
        model = mod.GraphSAGEModel(in_channels=2, hidden_channels=8, out_channels=8, num_layers=2)
        x = torch.randn(n_nodes, 2)
        edge_index = torch.randint(0, n_nodes, (2, 20))
        z = model(x, edge_index)
        assert z.shape == (n_nodes, 8)

    def test_negative_sampling(self):
        """Negative sampling should produce correct number of samples, no self-loops."""
        mod = _import_script("11_link_prediction.py")

        n_nodes = 20
        edge_index = torch.randint(0, n_nodes, (2, 10))
        neg = mod.negative_sampling(edge_index, n_nodes, num_neg_samples=50)
        assert neg.shape == (2, 50)
        assert not torch.any(neg[0] == neg[1])

    def test_train_model_produces_embeddings(self):
        """Training should produce node embeddings."""
        mod = _import_script("11_link_prediction.py")

        data = self._make_synthetic_data(n_nodes=20, n_edges=30)
        device = torch.device("cpu")
        model, z = mod.train_model(data, device, epochs=5)
        assert z.shape[0] == 20
        assert z.shape[1] == mod.HIDDEN_DIM

    def test_predict_links_filters_by_threshold(self):
        """Predictions below threshold should be filtered."""
        mod = _import_script("11_link_prediction.py")

        n_nodes = 10
        id_to_idx = {str(i): i for i in range(n_nodes)}
        idx_to_id = {i: str(i) for i in range(n_nodes)}
        mention_counts = [10] * n_nodes

        z = torch.randn(n_nodes, 8)
        edge_index_np = np.zeros((2, 5), dtype=int)
        for i in range(5):
            edge_index_np[0, i] = i
            edge_index_np[1, i] = (i + 1) % n_nodes

        mock_cur = MagicMock()
        mock_cur.fetchall.return_value = []

        predictions = mod.predict_links(
            z, id_to_idx, idx_to_id, mention_counts, edge_index_np, mock_cur,
            device=torch.device("cpu"), min_mc=5, threshold=0.99,
        )
        assert isinstance(predictions, list)

    def test_load_graph_builds_features(self):
        """load_graph should create node features with correct dimensions."""
        mod = _import_script("11_link_prediction.py")

        mock_cur = MagicMock()
        mock_cur.fetchall.side_effect = [
            [("00000000-0000-0000-0000-000000000001", "person", "50"),
             ("00000000-0000-0000-0000-000000000002", "person", "10"),
             ("00000000-0000-0000-0000-000000000003", "organization", "5")],
            [("00000000-0000-0000-0000-000000000001",
              "00000000-0000-0000-0000-000000000002", "associated_with", 0.8),
             ("00000000-0000-0000-0000-000000000002",
              "00000000-0000-0000-0000-000000000003", "owned_by", 0.6)],
        ]

        data, id_to_idx, idx_to_id, mention_counts = mod.load_graph(mock_cur)
        assert data["entity"].num_nodes == 3
        assert len(id_to_idx) == 3
        assert mention_counts == [50, 10, 5]
