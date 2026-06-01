"""
Unit tests for the elevation metric in scorer.py.

Validates:
  - Flat route (all same elevation) → score ≈ 0.0
  - Hilly route (large elevation changes) → score near 1.0 (capped at 1.0)
  - Unavailable elevation data (None) → score = 0.5, degraded = ["elevation"]
  - Result is always in [0, 1]
  - Zero-length route → score = 0.0 (avoid division by zero)
  - Single-point elevation data → score = 0.0 (no deltas possible)

Requirements: R3.1, R3.3, R6.1
Design reference: Data Models / Scoring model (Elevation)
"""

from __future__ import annotations

import sys
import os

import pytest

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from scorer import compute_elevation
from config import ELEV_REF


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _score(elevation_data, length_m):
    """Convenience wrapper that returns just the score."""
    score, _ = compute_elevation(elevation_data, length_m)
    return score


def _degraded(elevation_data, length_m):
    """Convenience wrapper that returns just the degraded list."""
    _, degraded = compute_elevation(elevation_data, length_m)
    return degraded


# ---------------------------------------------------------------------------
# Unavailable elevation source (R3.3)
# ---------------------------------------------------------------------------

class TestUnavailableElevation:
    """When elevation_data is None, return neutral 0.5 and mark as degraded."""

    def test_none_returns_score_0_5(self):
        score, _ = compute_elevation(None, 10_000.0)
        assert score == 0.5

    def test_none_returns_degraded_elevation(self):
        _, degraded = compute_elevation(None, 10_000.0)
        assert degraded == ["elevation"]

    def test_none_with_zero_length_still_returns_0_5(self):
        """Even with zero length, None data must return the neutral fallback."""
        score, degraded = compute_elevation(None, 0.0)
        assert score == 0.5
        assert degraded == ["elevation"]

    def test_none_degraded_list_has_exactly_one_entry(self):
        _, degraded = compute_elevation(None, 5_000.0)
        assert len(degraded) == 1
        assert degraded[0] == "elevation"


# ---------------------------------------------------------------------------
# Flat route
# ---------------------------------------------------------------------------

class TestFlatRoute:
    """A route with constant elevation should score ≈ 0."""

    def test_flat_route_score_is_zero(self):
        flat = [100.0] * 10
        score = _score(flat, 10_000.0)
        assert score == pytest.approx(0.0, abs=1e-9)

    def test_flat_route_no_degraded(self):
        flat = [200.0] * 5
        assert _degraded(flat, 5_000.0) == []

    def test_flat_route_various_elevations_same_value(self):
        """Any constant elevation value should produce score 0."""
        for elev in [0.0, 50.0, 500.0, -10.0]:
            flat = [elev] * 8
            assert _score(flat, 8_000.0) == pytest.approx(0.0, abs=1e-9)


# ---------------------------------------------------------------------------
# Hilly route
# ---------------------------------------------------------------------------

class TestHillyRoute:
    """A route with large elevation changes should score near or at 1.0."""

    def test_hilly_route_score_near_one(self):
        """Alternating 0/100 m over 1 km → 900 m/km >> ELEV_REF → capped at 1.0."""
        # 10 points alternating 0 and 100 m → 9 deltas of 100 m each = 900 m total
        # length = 1 km → m_per_km = 900 >> ELEV_REF (8.0) → score = 1.0
        hilly = [0.0 if i % 2 == 0 else 100.0 for i in range(10)]
        score = _score(hilly, 1_000.0)
        assert score == pytest.approx(1.0, abs=1e-9)

    def test_hilly_route_score_capped_at_one(self):
        """Score must never exceed 1.0 regardless of how extreme the elevation is."""
        extreme = [0.0, 10_000.0, 0.0, 10_000.0]
        score = _score(extreme, 1_000.0)
        assert score <= 1.0

    def test_moderate_hilly_route_score_between_zero_and_one(self):
        """A moderate route should produce a score strictly between 0 and 1."""
        # 2 points, delta = ELEV_REF m over 1 km → m_per_km = ELEV_REF → score = 1.0
        # Use half ELEV_REF to get 0.5
        half_ref = [0.0, ELEV_REF / 2.0 * 1.0]  # 4 m delta over 1 km → 4 m/km → 0.5
        score = _score(half_ref, 1_000.0)
        assert 0.0 < score < 1.0
        assert score == pytest.approx(0.5, abs=1e-9)

    def test_hilly_route_no_degraded(self):
        hilly = [0.0, 50.0, 0.0, 50.0]
        assert _degraded(hilly, 2_000.0) == []


# ---------------------------------------------------------------------------
# Zero-length route
# ---------------------------------------------------------------------------

class TestZeroLengthRoute:
    """A zero-length route must return 0.0 without raising (avoid division by zero)."""

    def test_zero_length_returns_zero(self):
        score = _score([100.0, 200.0, 150.0], 0.0)
        assert score == pytest.approx(0.0, abs=1e-9)

    def test_zero_length_no_degraded(self):
        assert _degraded([100.0, 200.0], 0.0) == []

    def test_negative_length_returns_zero(self):
        """Negative length is treated the same as zero (guard against bad input)."""
        score = _score([100.0, 200.0], -500.0)
        assert score == pytest.approx(0.0, abs=1e-9)


# ---------------------------------------------------------------------------
# Single-point elevation data
# ---------------------------------------------------------------------------

class TestSinglePoint:
    """A single elevation sample has no consecutive pairs → score = 0."""

    def test_single_point_returns_zero(self):
        score = _score([250.0], 5_000.0)
        assert score == pytest.approx(0.0, abs=1e-9)

    def test_single_point_no_degraded(self):
        assert _degraded([250.0], 5_000.0) == []


# ---------------------------------------------------------------------------
# Score always in [0, 1]
# ---------------------------------------------------------------------------

class TestScoreRange:
    """The score must always be in [0, 1] for any valid input."""

    @pytest.mark.parametrize("elevation_data,length_m", [
        ([0.0, 0.0, 0.0], 1_000.0),                          # flat
        ([0.0, 100.0, 0.0], 1_000.0),                        # moderate
        ([0.0, 10_000.0], 1_000.0),                          # extreme
        ([100.0] * 100, 50_000.0),                           # long flat
        ([float(i) for i in range(100)], 10_000.0),          # steady climb
        ([float(i % 10) for i in range(50)], 5_000.0),       # oscillating
    ])
    def test_score_in_unit_interval(self, elevation_data, length_m):
        score = _score(elevation_data, length_m)
        assert 0.0 <= score <= 1.0, f"Score {score} out of [0, 1]"

    def test_none_score_in_unit_interval(self):
        score = _score(None, 10_000.0)
        assert 0.0 <= score <= 1.0


# ---------------------------------------------------------------------------
# Normalization correctness
# ---------------------------------------------------------------------------

class TestNormalization:
    """Verify the normalization formula: min(m_per_km / ELEV_REF, 1.0)."""

    def test_exactly_elev_ref_per_km_gives_score_one(self):
        """When m_per_km == ELEV_REF, score should be exactly 1.0."""
        # 2 points, delta = ELEV_REF m, length = 1 km → m_per_km = ELEV_REF
        score = _score([0.0, ELEV_REF], 1_000.0)
        assert score == pytest.approx(1.0, abs=1e-9)

    def test_half_elev_ref_per_km_gives_score_half(self):
        """When m_per_km == ELEV_REF / 2, score should be 0.5."""
        score = _score([0.0, ELEV_REF / 2.0], 1_000.0)
        assert score == pytest.approx(0.5, abs=1e-9)

    def test_quarter_elev_ref_per_km_gives_score_quarter(self):
        score = _score([0.0, ELEV_REF / 4.0], 1_000.0)
        assert score == pytest.approx(0.25, abs=1e-9)

    def test_double_elev_ref_per_km_capped_at_one(self):
        """When m_per_km > ELEV_REF, score is capped at 1.0."""
        score = _score([0.0, ELEV_REF * 2.0], 1_000.0)
        assert score == pytest.approx(1.0, abs=1e-9)

    def test_absolute_deltas_used(self):
        """Descents count the same as ascents (absolute delta)."""
        ascending = _score([0.0, 10.0], 1_000.0)
        descending = _score([10.0, 0.0], 1_000.0)
        assert ascending == pytest.approx(descending, abs=1e-9)
