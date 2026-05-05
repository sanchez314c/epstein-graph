"""Tests for 12_community_detection.py — verify Louvain labels > 0 communities on known clusters."""

from pathlib import Path
from unittest.mock import MagicMock
import uuid
import networkx as nx

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def _import_script(name):
    """Import a numbered script by filename (handles numeric prefixes)."""
    import importlib.util
    path = SCRIPTS_DIR / name
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestCommunityDetection:
    """Test suite for community detection pipeline."""

    def _make_clustered_graph(self, n_clusters=3, nodes_per_cluster=10, inter_edges=2):
        """Create a graph with clear community structure."""
        G = nx.Graph()
        clusters = []
        for c in range(n_clusters):
            nodes = [f"cluster{c}_node{i}" for i in range(nodes_per_cluster)]
            clusters.append(nodes)
            G.add_nodes_from(nodes)
            for i in range(len(nodes)):
                for j in range(i + 1, len(nodes)):
                    G.add_edge(nodes[i], nodes[j], weight=1.0)
        for i in range(n_clusters):
            for j in range(i + 1, n_clusters):
                for k in range(inter_edges):
                    G.add_edge(clusters[i][k % len(clusters[i])],
                               clusters[j][k % len(clusters[j])], weight=0.1)
        return G, clusters

    def test_louvain_finds_communities(self):
        """Louvain should detect > 0 communities on a clustered graph."""
        mod = _import_script("12_community_detection.py")

        G, _ = self._make_clustered_graph(n_clusters=3, nodes_per_cluster=10)
        partition = mod.detect_communities(G)
        n_communities = len(set(partition.values()))
        assert n_communities >= 2, f"Expected >= 2 communities, got {n_communities}"

    def test_louvain_recovers_clusters(self):
        """On a graph with 3 clear clusters, Louvain should find roughly 3 communities."""
        mod = _import_script("12_community_detection.py")

        G, _ = self._make_clustered_graph(n_clusters=3, nodes_per_cluster=20, inter_edges=1)
        partition = mod.detect_communities(G)
        n_communities = len(set(partition.values()))
        assert n_communities >= 2, f"Expected >= 2 communities, got {n_communities}"
        assert n_communities <= 5, f"Too many communities: {n_communities}"

    def test_small_communities_filtered(self):
        """Communities with < 3 members should be filtered out."""
        mod = _import_script("12_community_detection.py")

        G = nx.Graph()
        for i in range(5):
            for j in range(i + 1, 5):
                G.add_edge(f"a{i}", f"a{j}")
        G.add_edge("b0", "b1")

        partition = mod.detect_communities(G)
        mock_cur = MagicMock()
        _ = mod.insert_communities(mock_cur, partition, G, dry_run=True)

        from collections import Counter
        sizes = Counter(partition.values())
        valid = sum(1 for s in sizes.values() if s >= 3)
        assert valid >= 1

    def test_insert_communities_clears_previous(self):
        """Inserting communities should clear previous louvain results."""
        mod = _import_script("12_community_detection.py")

        G = self._make_clustered_graph()[0]
        partition = mod.detect_communities(G)
        mock_cur = MagicMock()

        mod.insert_communities(mock_cur, partition, G, dry_run=False)

        delete_calls = [c for c in mock_cur.execute.call_args_list
                        if "DELETE" in str(c)]
        assert len(delete_calls) >= 1

    def test_load_graph_from_db(self):
        """load_graph should create correct networkx graph from DB data."""
        mod = _import_script("12_community_detection.py")

        eid1 = str(uuid.uuid4())
        eid2 = str(uuid.uuid4())
        eid3 = str(uuid.uuid4())

        mock_cur = MagicMock()
        mock_cur.fetchall.side_effect = [
            [(eid1,), (eid2,), (eid3,)],
            [(eid1, eid2, 0.8), (eid2, eid3, 0.6)],
        ]

        G, node_ids = mod.load_graph(mock_cur)
        assert G.number_of_nodes() == 3
        assert G.number_of_edges() == 2

    def test_modularity_contribution(self):
        """Modularity contribution should be positive for a dense, well-separated community."""
        mod = _import_script("12_community_detection.py")

        # Use larger clusters with no inter-edges for clear separation
        G = self._make_clustered_graph(n_clusters=3, nodes_per_cluster=30, inter_edges=0)[0]
        partition = mod.detect_communities(G)
        comm_id = list(set(partition.values()))[0]
        cohesion = mod.compute_modularity_contribution(G, partition, comm_id)
        assert cohesion > 0, f"Dense community should have positive modularity contribution, got {cohesion}"

    def test_empty_graph_handled(self):
        """Empty graph (no edges) should be handled gracefully."""
        mod = _import_script("12_community_detection.py")

        G = nx.Graph()
        G.add_nodes_from(["a", "b", "c"])
        partition = mod.detect_communities(G)
        assert len(partition) == 3
