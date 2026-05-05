"""Tests for 13_centrality.py — verify PageRank sums to ~1 and centrality computation."""

from pathlib import Path
from unittest.mock import MagicMock
import uuid
import json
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


class TestCentrality:
    """Test suite for centrality metrics."""

    def _make_star_graph(self, n=10):
        """Star graph: center node connected to n-1 leaves. Returns str-labeled graph."""
        G = nx.star_graph(n - 1)
        mapping = {i: f"node_{i}" for i in range(n)}
        return nx.relabel_nodes(G, mapping)

    def _make_path_graph(self, n=10):
        """Path graph: linear chain."""
        G = nx.path_graph(n)
        mapping = {i: f"node_{i}" for i in range(n)}
        return nx.relabel_nodes(G, mapping)

    def test_pagerank_sums_to_one(self):
        """PageRank values should sum to approximately 1."""
        mod = _import_script("13_centrality.py")

        G = self._make_star_graph(20)
        pagerank, _, _ = mod.compute_centralities(G)
        total = sum(pagerank.values())
        assert abs(total - 1.0) < 0.01, f"PageRank sum = {total}, expected ~1.0"

    def test_pagerank_sums_to_one_path(self):
        """PageRank sum on path graph."""
        mod = _import_script("13_centrality.py")

        G = self._make_path_graph(15)
        pagerank, _, _ = mod.compute_centralities(G)
        total = sum(pagerank.values())
        assert abs(total - 1.0) < 0.01, f"PageRank sum = {total}, expected ~1.0"

    def test_star_center_highest_betweenness(self):
        """Center of star graph should have highest betweenness centrality."""
        mod = _import_script("13_centrality.py")

        G = self._make_star_graph(10)
        pagerank, betweenness, eigenvector = mod.compute_centralities(G)
        # In our relabeled graph, center is "node_0"
        center = "node_0"
        assert betweenness[center] == max(betweenness.values()), \
            f"Center betweenness {betweenness[center]} != max {max(betweenness.values())}"

    def test_write_centralities_dry_run(self):
        """Dry run should not execute DB updates."""
        mod = _import_script("13_centrality.py")

        G = self._make_star_graph(5)
        pagerank, betweenness, eigenvector = mod.compute_centralities(G)

        mock_cur = MagicMock()
        updated = mod.write_centralities(mock_cur, pagerank, betweenness, eigenvector, dry_run=True)

        assert updated == 5
        mock_cur.execute.assert_not_called()

    def test_write_centralities_jsonb_merge(self):
        """Write should merge centrality into existing metadata JSONB."""
        mod = _import_script("13_centrality.py")

        G = self._make_star_graph(5)
        pagerank, betweenness, eigenvector = mod.compute_centralities(G)

        mock_cur = MagicMock()
        updated = mod.write_centralities(mock_cur, pagerank, betweenness, eigenvector, dry_run=False)

        assert updated == 5
        assert mock_cur.execute.call_count == 5

        first_sql = mock_cur.execute.call_args_list[0][0][0]
        assert "jsonb_build_object" in first_sql
        assert "centrality" in first_sql

        first_args = mock_cur.execute.call_args_list[0][0][1]
        centrality_json = json.loads(first_args[0])
        assert "pagerank" in centrality_json
        assert "betweenness" in centrality_json
        assert "eigenvector" in centrality_json

    def test_load_graph(self):
        """load_graph should correctly build networkx graph from DB."""
        mod = _import_script("13_centrality.py")

        eid1 = str(uuid.uuid4())
        eid2 = str(uuid.uuid4())

        mock_cur = MagicMock()
        mock_cur.fetchall.side_effect = [
            [(eid1,), (eid2,)],
            [(eid1, eid2)],
        ]

        G, id_set = mod.load_graph(mock_cur)
        assert G.number_of_nodes() == 2
        assert G.number_of_edges() == 1
        assert id_set == {eid1, eid2}

    def test_empty_graph_handled(self):
        """No edges = early exit, no computation."""
        mod = _import_script("13_centrality.py")

        eid = str(uuid.uuid4())
        mock_cur = MagicMock()
        mock_cur.fetchall.side_effect = [
            [(eid,)],
            [],
        ]

        G, id_set = mod.load_graph(mock_cur)
        assert G.number_of_edges() == 0
