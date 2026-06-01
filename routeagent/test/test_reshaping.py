"""
Unit tests for the reshaping module (rank_areas_by_segment_score, choose_via_points).

Requirements: R4.1
Design reference: Data Models / Reshaping loop
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights
from models import Candidate, RouteSummary, ScoredCandidate, Span
from reshaping import rank_areas_by_segment_score, choose_via_points


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_scored_candidate(
    points: list[tuple[float, float]],
    length_m: int = 10000,
    total_score: float = 0.5,
) -> ScoredCandidate:
    """Create a minimal ScoredCandidate for testing."""
    candidate = Candidate(
        polyline="dummy_polyline",
        points=points,
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=[],
        actions=[],
    )
    return ScoredCandidate(
        candidate=candidate,
        scores={
            "curvature": 0.5,
            "elevation": 0.5,
            "nature": 0.5,
            "street_quality": 0.5,
            "total": total_score,
        },
        degraded=[],
    )


def _make_route_points(n: int = 20) -> list[tuple[float, float]]:
    """Generate a simple north-south route with n points."""
    # Route from (48.0, 8.0) heading north to (48.1, 8.0)
    return [(48.0 + i * 0.1 / (n - 1), 8.0) for i in range(n)]


def _make_zigzag_points(n: int = 20) -> list[tuple[float, float]]:
    """Generate a zigzag route with n points (alternating east/west)."""
    points = []
    for i in range(n):
        lat = 48.0 + i * 0.005
        lng = 8.0 + (0.002 if i % 2 == 0 else -0.002)
        points.append((lat, lng))
    return points


# ---------------------------------------------------------------------------
# Tests: rank_areas_by_segment_score
# ---------------------------------------------------------------------------


class TestRankAreasBySegmentScore:
    """Tests for rank_areas_by_segment_score."""

    def test_returns_segments_sorted_by_score_ascending(self):
        """Segments should be sorted by score ascending (worst first)."""
        weights = Weights(curvature=0.40, elevation=0.30, nature=0.15, street_quality=0.15)
        # Use a zigzag route so segments have varying curvature scores
        points = _make_zigzag_points(30)
        sc = _make_scored_candidate(points, length_m=5000)

        result = rank_areas_by_segment_score([sc], weights, n_segments=5)

        assert len(result) > 0
        # Verify ascending sort by score
        scores = [r["score"] for r in result]
        assert scores == sorted(scores), f"Scores not sorted ascending: {scores}"

    def test_returns_empty_for_no_candidates(self):
        """Empty candidate list should return empty ranked areas."""
        weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        result = rank_areas_by_segment_score([], weights, n_segments=10)
        assert result == []

    def test_returns_empty_for_degenerate_geometry(self):
        """A candidate with fewer than 2 points should return empty."""
        weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        sc = _make_scored_candidate([(48.0, 8.0)], length_m=0)

        result = rank_areas_by_segment_score([sc], weights, n_segments=5)
        assert result == []

    def test_each_result_has_required_keys(self):
        """Each result dict must have segment_idx, score, and midpoint."""
        weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        points = _make_route_points(20)
        sc = _make_scored_candidate(points, length_m=10000)

        result = rank_areas_by_segment_score([sc], weights, n_segments=5)

        for item in result:
            assert "segment_idx" in item
            assert "score" in item
            assert "midpoint" in item
            assert isinstance(item["segment_idx"], int)
            assert isinstance(item["score"], float)
            assert isinstance(item["midpoint"], tuple)
            assert len(item["midpoint"]) == 2

    def test_uses_best_candidate(self):
        """Should use the candidate with the highest total score."""
        weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        points_low = _make_route_points(10)
        points_high = _make_zigzag_points(20)

        sc_low = _make_scored_candidate(points_low, length_m=5000, total_score=0.3)
        sc_high = _make_scored_candidate(points_high, length_m=5000, total_score=0.8)

        result = rank_areas_by_segment_score([sc_low, sc_high], weights, n_segments=5)

        # Should have results (from the zigzag route which has more points)
        assert len(result) > 0

    def test_n_segments_limits_output(self):
        """Number of returned segments should not exceed n_segments."""
        weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        points = _make_route_points(50)
        sc = _make_scored_candidate(points, length_m=20000)

        result = rank_areas_by_segment_score([sc], weights, n_segments=8)
        assert len(result) <= 8


# ---------------------------------------------------------------------------
# Tests: choose_via_points
# ---------------------------------------------------------------------------


class TestChooseViaPoints:
    """Tests for choose_via_points."""

    def test_returns_1_to_3_via_points(self):
        """Should return between 1 and 3 via point strings."""
        ranked = [
            {"segment_idx": 0, "score": 0.2, "midpoint": (48.05, 8.0)},
            {"segment_idx": 1, "score": 0.3, "midpoint": (48.06, 8.0)},
            {"segment_idx": 2, "score": 0.4, "midpoint": (48.07, 8.0)},
            {"segment_idx": 3, "score": 0.5, "midpoint": (48.08, 8.0)},
        ]
        origin = "48.0,8.0"
        dest = "48.1,8.0"
        fastest_length_m = 11000.0  # ~11 km

        result = choose_via_points(ranked, origin, dest, fastest_length_m)

        assert 1 <= len(result) <= 3

    def test_via_points_formatted_as_lat_lng_strings(self):
        """Each via point should be a 'lat,lng' string."""
        ranked = [
            {"segment_idx": 0, "score": 0.2, "midpoint": (48.05, 8.01)},
        ]
        origin = "48.0,8.0"
        dest = "48.1,8.0"
        fastest_length_m = 15000.0

        result = choose_via_points(ranked, origin, dest, fastest_length_m)

        assert len(result) >= 1
        for via in result:
            assert isinstance(via, str)
            parts = via.split(",")
            assert len(parts) == 2
            # Should be parseable as floats
            float(parts[0])
            float(parts[1])

    def test_empty_ranked_areas_returns_empty(self):
        """Empty ranked areas should return an empty via list."""
        result = choose_via_points([], "48.0,8.0", "48.1,8.0", 10000.0)
        assert result == []

    def test_respects_max_via_limit(self):
        """Should never return more than max_via points."""
        ranked = [
            {"segment_idx": i, "score": 0.1 * i, "midpoint": (48.0 + 0.01 * i, 8.0)}
            for i in range(10)
        ]
        origin = "48.0,8.0"
        dest = "48.1,8.0"
        fastest_length_m = 50000.0  # generous budget

        result = choose_via_points(ranked, origin, dest, fastest_length_m, max_via=2)
        assert len(result) <= 2

    def test_via_points_ordered_along_route_not_by_score(self):
        """Chosen vias must be ordered by route position (segment_idx), not score —
        otherwise HERE routes through them out of order and the route doubles back."""
        # Ranked by score ascending (worst first), but segment_idx is NOT monotonic:
        # the worst segment is late on the route, the next is early.
        ranked = [
            {"segment_idx": 7, "score": 0.10, "midpoint": (48.07, 8.0)},
            {"segment_idx": 1, "score": 0.20, "midpoint": (48.01, 8.0)},
            {"segment_idx": 4, "score": 0.30, "midpoint": (48.04, 8.0)},
        ]
        origin = "48.0,8.0"
        dest = "48.1,8.0"
        fastest_length_m = 50000.0  # generous budget so all three are kept

        result = choose_via_points(ranked, origin, dest, fastest_length_m, max_via=3)

        # Ordered by segment_idx (1, 4, 7) → latitudes increase along the route.
        assert result == ["48.01,8.0", "48.04,8.0", "48.07,8.0"]

    def test_detour_budget_filters_distant_points(self):
        """Via points that exceed the detour budget should be excluded."""
        # Place a via point very far from the corridor
        ranked = [
            {"segment_idx": 0, "score": 0.1, "midpoint": (50.0, 12.0)},  # far away
        ]
        origin = "48.0,8.0"
        dest = "48.1,8.0"
        fastest_length_m = 11000.0  # ~11 km, budget = 15.4 km

        result = choose_via_points(ranked, origin, dest, fastest_length_m, detour_budget=1.40)

        # The distant point should be filtered out
        assert result == []

    def test_zero_fastest_length_returns_empty(self):
        """Zero fastest_length_m should return empty (avoid division issues)."""
        ranked = [
            {"segment_idx": 0, "score": 0.2, "midpoint": (48.05, 8.0)},
        ]
        result = choose_via_points(ranked, "48.0,8.0", "48.1,8.0", 0.0)
        assert result == []
