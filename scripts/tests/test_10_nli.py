"""Tests for 10_nli_contradictions.py — verify NLI pair selection and scoring."""

import sys
import os
from pathlib import Path
from unittest.mock import MagicMock, patch
import uuid
import torch

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def _import_script(name):
    """Import a numbered script by filename (handles numeric prefixes)."""
    import importlib.util
    path = SCRIPTS_DIR / name
    spec = importlib.util.spec_from_file_location(name.replace(".", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestNLIContradictions:
    """Test suite for NLI contradiction detection."""

    def _make_claim(self, cid=None, subj=None, pred="visited", obj="Florida",
                    quote="He went to Florida", conf=0.9):
        if cid is None:
            cid = uuid.uuid4()
        if subj is None:
            subj = uuid.uuid4()
        return (cid, subj, pred, obj, quote, conf)

    def test_pair_selection_different_object(self):
        """Two claims about same subject+predicate but different object_text should pair."""
        mod = _import_script("10_nli_contradictions.py")

        subj = uuid.uuid4()
        claims = [
            self._make_claim(subj=subj, pred="resides_in", obj="Florida",
                             quote="Lives in Florida"),
            self._make_claim(subj=subj, pred="resides_in", obj="New York",
                             quote="Lives in New York"),
        ]

        pairs = mod.find_candidate_pairs(claims)
        assert len(pairs) == 1
        assert pairs[0]["premise"] == "Lives in Florida"
        assert pairs[0]["hypothesis"] == "Lives in New York"

    def test_pair_selection_same_object_skipped(self):
        """Two claims with identical object_text should NOT pair."""
        mod = _import_script("10_nli_contradictions.py")

        subj = uuid.uuid4()
        claims = [
            self._make_claim(subj=subj, pred="resides_in", obj="Florida",
                             quote="Lives in Florida source A"),
            self._make_claim(subj=subj, pred="resides_in", obj="Florida",
                             quote="Lives in Florida source B"),
        ]

        pairs = mod.find_candidate_pairs(claims)
        assert len(pairs) == 0

    def test_pair_selection_different_subject_no_pair(self):
        """Claims about different subjects should not pair."""
        mod = _import_script("10_nli_contradictions.py")

        claims = [
            self._make_claim(subj=uuid.uuid4(), pred="resides_in", obj="Florida",
                             quote="A lives in Florida"),
            self._make_claim(subj=uuid.uuid4(), pred="resides_in", obj="New York",
                             quote="B lives in New York"),
        ]

        pairs = mod.find_candidate_pairs(claims)
        assert len(pairs) == 0

    def test_pair_selection_multiple_claims_grouped(self):
        """Three claims about same subject+predicate -> 3 pairs (C(3,2))."""
        mod = _import_script("10_nli_contradictions.py")

        subj = uuid.uuid4()
        claims = [
            self._make_claim(subj=subj, pred="age", obj="45", quote="He is 45"),
            self._make_claim(subj=subj, pred="age", obj="50", quote="He is 50"),
            self._make_claim(subj=subj, pred="age", obj="55", quote="He is 55"),
        ]

        pairs = mod.find_candidate_pairs(claims)
        assert len(pairs) == 3

    def test_empty_claims_handled(self):
        """Empty claim list -> empty pairs."""
        mod = _import_script("10_nli_contradictions.py")
        pairs = mod.find_candidate_pairs([])
        assert len(pairs) == 0

    def test_classify_nli_returns_probs(self):
        """Verify NLI classification returns (pair, prob) tuples."""
        mod = _import_script("10_nli_contradictions.py")

        mock_model = MagicMock()
        mock_output = MagicMock()
        mock_output.logits = torch.tensor([[0.85, 0.05, 0.10]])
        mock_model.return_value = mock_output

        mock_tokenizer = MagicMock()
        mock_tokenizer.return_value = {"input_ids": torch.tensor([[1, 2]]),
                                       "attention_mask": torch.tensor([[1, 1]])}

        pairs = [
            {"subject": str(uuid.uuid4()), "claim_a_id": uuid.uuid4(),
             "claim_b_id": uuid.uuid4(), "premise": "Text A", "hypothesis": "Text B"},
        ]

        results = mod.classify_nli(pairs, mock_tokenizer, mock_model, "cpu", batch_size=16)
        assert len(results) == 1
        pair, prob = results[0]
        assert isinstance(prob, float)
        assert 0.0 <= prob <= 1.0

    def test_existing_pairs_deduped(self):
        """Pairs already in contradiction table should be skipped."""
        mod = _import_script("10_nli_contradictions.py")

        mock_cur = MagicMock()
        aid = uuid.uuid4()
        bid = uuid.uuid4()
        mock_cur.fetchall.return_value = [(aid, bid)]
        existing = mod.fetch_existing_pairs(mock_cur)
        assert (str(aid), str(bid)) in existing
