"""Unit tests for observe fidelity pure helper functions.

These tests validate the statistical helper functions used by the observe
mode fidelity test (test_observe_fidelity.py) without requiring any API calls.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_observe_fidelity import (
    _edit_distance,
    _normalized_edit_distance,
    _permutation_test,
    _match_count,
    _match_names_set,
    _match_names_sequence,
)


# ---------------------------------------------------------------------------
# _edit_distance tests
# ---------------------------------------------------------------------------

def test_edit_distance_identical_sequences():
    """Identical sequences should have edit distance 0."""
    assert _edit_distance(["a", "b", "c"], ["a", "b", "c"]) == 0
    assert _edit_distance(["x"], ["x"]) == 0
    assert _edit_distance([], []) == 0


def test_edit_distance_completely_different():
    """Completely different sequences of same length should equal length."""
    assert _edit_distance(["a", "b", "c"], ["x", "y", "z"]) == 3
    assert _edit_distance(["foo"], ["bar"]) == 1


def test_edit_distance_empty_sequences():
    """Empty sequences should have edit distance 0."""
    assert _edit_distance([], []) == 0


def test_edit_distance_one_empty():
    """One empty sequence should equal length of other sequence."""
    assert _edit_distance(["a", "b", "c"], []) == 3
    assert _edit_distance([], ["x", "y"]) == 2


def test_edit_distance_single_element():
    """Single element sequences."""
    assert _edit_distance(["a"], ["a"]) == 0
    assert _edit_distance(["a"], ["b"]) == 1


def test_edit_distance_insertions():
    """Test insertions (one sequence is a subsequence of another)."""
    assert _edit_distance(["a", "b"], ["a", "x", "b"]) == 1
    assert _edit_distance(["a", "c"], ["a", "b", "c"]) == 1


def test_edit_distance_deletions():
    """Test deletions (one sequence is shorter)."""
    assert _edit_distance(["a", "b", "c"], ["a", "c"]) == 1
    assert _edit_distance(["a", "b", "c", "d"], ["a", "d"]) == 2


def test_edit_distance_known_values():
    """Test known edit distance values."""
    # "kitten" -> "sitting" has edit distance 3 (substitute k->s, substitute e->i, insert g)
    assert _edit_distance(list("kitten"), list("sitting")) == 3
    # Tool call sequence example
    assert _edit_distance(
        ["query_aes", "lookup_trial"],
        ["query_aes", "query_aes", "lookup_trial"]
    ) == 1  # one insertion


# ---------------------------------------------------------------------------
# _normalized_edit_distance tests
# ---------------------------------------------------------------------------

def test_normalized_edit_distance_identical():
    """Identical sequences should have normalized distance 0.0."""
    assert _normalized_edit_distance(["a", "b", "c"], ["a", "b", "c"]) == 0.0
    assert _normalized_edit_distance(["x"], ["x"]) == 0.0


def test_normalized_edit_distance_completely_different():
    """Completely different sequences should have normalized distance 1.0."""
    assert _normalized_edit_distance(["a", "b", "c"], ["x", "y", "z"]) == 1.0
    assert _normalized_edit_distance(["foo"], ["bar"]) == 1.0


def test_normalized_edit_distance_both_empty():
    """Both empty should return 0.0 (defined as identical)."""
    assert _normalized_edit_distance([], []) == 0.0


def test_normalized_edit_distance_one_empty():
    """One empty sequence should return 1.0 (maximum distance)."""
    assert _normalized_edit_distance(["a", "b", "c"], []) == 1.0
    assert _normalized_edit_distance([], ["x", "y"]) == 1.0


def test_normalized_edit_distance_partial_match():
    """Partial matches should give intermediate values."""
    # ["a", "b"] vs ["a", "c"]: edit distance 1, max length 2 → 0.5
    assert _normalized_edit_distance(["a", "b"], ["a", "c"]) == 0.5
    # ["a", "b", "c"] vs ["a", "b"]: edit distance 1, max length 3 → 0.333...
    result = _normalized_edit_distance(["a", "b", "c"], ["a", "b"])
    assert abs(result - 1/3) < 0.001


# ---------------------------------------------------------------------------
# _permutation_test tests
# ---------------------------------------------------------------------------

def test_permutation_test_identical_distributions():
    """Identical distributions should have high p-value (≥ 0.05)."""
    # Same sequences repeated
    u_runs = [["a", "b"], ["a", "b"], ["a", "b"]]
    o_runs = [["a", "b"], ["a", "b"], ["a", "b"]]

    result = _permutation_test(u_runs, o_runs, n_permutations=1000, seed=42)

    assert result["p_value"] >= 0.05
    assert result["statistic"] == 0.0  # No difference
    assert result["n_permutations"] == 1000


def test_permutation_test_very_different_distributions():
    """Very different distributions should have positive test statistic."""
    # U runs are all identical (low self-distance)
    u_runs = [["a", "b"], ["a", "b"], ["a", "b"]]
    # O runs are all completely different from U (high cross-distance)
    o_runs = [["x", "y"], ["x", "y"], ["x", "y"]]

    result = _permutation_test(u_runs, o_runs, n_permutations=1000, seed=42)

    # Should detect difference: O↔U distance > U↔U distance
    assert result["statistic"] > 0.5  # Strong positive difference
    assert result["mean_uu_distance"] == 0.0  # U runs are identical
    assert result["mean_ou_distance"] == 1.0  # O runs completely different from U


def test_permutation_test_deterministic_with_seed():
    """Same seed should give same results."""
    u_runs = [["a", "b"], ["a", "c"], ["a", "d"]]
    o_runs = [["x", "y"], ["x", "z"], ["x", "w"]]

    result1 = _permutation_test(u_runs, o_runs, n_permutations=500, seed=42)
    result2 = _permutation_test(u_runs, o_runs, n_permutations=500, seed=42)

    assert result1["p_value"] == result2["p_value"]
    assert result1["statistic"] == result2["statistic"]


def test_permutation_test_result_structure():
    """Check that result dict has expected keys and types."""
    u_runs = [["a"], ["b"]]
    o_runs = [["c"], ["d"]]

    result = _permutation_test(u_runs, o_runs, n_permutations=100, seed=42)

    # Check required keys
    assert "statistic" in result
    assert "p_value" in result
    assert "n_permutations" in result
    assert "mean_uu_distance" in result
    assert "mean_ou_distance" in result

    # Check types
    assert isinstance(result["statistic"], float)
    assert isinstance(result["p_value"], float)
    assert isinstance(result["n_permutations"], int)
    assert isinstance(result["mean_uu_distance"], float)
    assert isinstance(result["mean_ou_distance"], float)

    # Check bounds
    assert 0.0 <= result["p_value"] <= 1.0
    assert result["n_permutations"] == 100


# ---------------------------------------------------------------------------
# _match_count tests
# ---------------------------------------------------------------------------

def test_match_count_same_length():
    """Same length sequences should match."""
    assert _match_count(["a", "b", "c"], ["x", "y", "z"]) is True
    assert _match_count(["a"], ["b"]) is True
    assert _match_count([], []) is True


def test_match_count_different_length():
    """Different length sequences should not match."""
    assert _match_count(["a", "b"], ["x", "y", "z"]) is False
    assert _match_count(["a"], []) is False
    assert _match_count([], ["a", "b"]) is False


def test_match_count_empty():
    """Both empty should match."""
    assert _match_count([], []) is True


# ---------------------------------------------------------------------------
# _match_names_set tests
# ---------------------------------------------------------------------------

def test_match_names_set_same_set_different_order():
    """Same elements in different order should match (set comparison)."""
    assert _match_names_set(["a", "b", "c"], ["c", "b", "a"]) is True
    assert _match_names_set(["x", "y"], ["y", "x"]) is True


def test_match_names_set_different_sets():
    """Different elements should not match."""
    assert _match_names_set(["a", "b"], ["a", "c"]) is False
    assert _match_names_set(["x", "y", "z"], ["x", "y"]) is False


def test_match_names_set_empty():
    """Both empty should match."""
    assert _match_names_set([], []) is True


def test_match_names_set_with_duplicates():
    """Sets ignore duplicates, so duplicates should match if unique elements are same."""
    assert _match_names_set(["a", "a", "b"], ["a", "b", "b"]) is True
    assert _match_names_set(["a", "a"], ["a"]) is True


# ---------------------------------------------------------------------------
# _match_names_sequence tests
# ---------------------------------------------------------------------------

def test_match_names_sequence_exact_match():
    """Exact sequence match should return True."""
    assert _match_names_sequence(["a", "b", "c"], ["a", "b", "c"]) is True
    assert _match_names_sequence(["x"], ["x"]) is True
    assert _match_names_sequence([], []) is True


def test_match_names_sequence_different_order():
    """Different order should return False (sequence comparison)."""
    assert _match_names_sequence(["a", "b", "c"], ["c", "b", "a"]) is False
    assert _match_names_sequence(["x", "y"], ["y", "x"]) is False


def test_match_names_sequence_different_elements():
    """Different elements should return False."""
    assert _match_names_sequence(["a", "b"], ["a", "c"]) is False
    assert _match_names_sequence(["x", "y", "z"], ["x", "y"]) is False


def test_match_names_sequence_with_duplicates():
    """Sequences preserve duplicates and order."""
    assert _match_names_sequence(["a", "a", "b"], ["a", "a", "b"]) is True
    assert _match_names_sequence(["a", "a", "b"], ["a", "b", "a"]) is False
    assert _match_names_sequence(["a", "a"], ["a"]) is False
