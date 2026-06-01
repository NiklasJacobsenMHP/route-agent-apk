"""
Unit tests for the curvature metric in scorer.py.

Validates:
  - Straight line (3+ collinear points) → curvature ≈ 0 (< 0.01)
  - Synthetic zigzag (alternating left/right turns) → curvature near 1.0 (> 0.8)
  - Single segment (2 points) → curvature = 0 (no triples to compute)
  - Very long straight route → still ≈ 0 regardless of length
  - Result is always in [0, 1]
  - Zero-length route → curvature = 0 (division-by-zero guard)

Requirements: R3.1, R6.1, R6.2
Design reference: Data Models / Scoring model (Curvature)
"""

from __future__ import annotations

import math
import sys
import os

import pytest

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from scorer import bearing, bearing_delta, compute_curvature


# ---------------------------------------------------------------------------
# bearing() tests
# ---------------------------------------------------------------------------

class TestBearing:
    """Verify compass bearing calculations."""

    def test_bearing_due_north(self):
        """Two points on the same longitude, second further north → bearing ≈ 0°."""
        b = bearing((0.0, 0.0), (1.0, 0.0))
        assert abs(b - 0.0) < 0.1 or abs(b - 360.0) < 0.1

    def test_bearing_due_east(self):
        """Two points on the same latitude, second further east → bearing ≈ 90°."""
        b = bearing((0.0, 0.0), (0.0, 1.0))
        assert abs(b - 90.0) < 0.5

    def test_bearing_due_south(self):
        """Two points on the same longitude, second further south → bearing ≈ 180°."""
        b = bearing((1.0, 0.0), (0.0, 0.0))
        assert abs(b - 180.0) < 0.1

    def test_bearing_due_west(self):
        """Two points on the same latitude, second further west → bearing ≈ 270°."""
        b = bearing((0.0, 1.0), (0.0, 0.0))
        assert abs(b - 270.0) < 0.5

    def test_bearing_result_in_range(self):
        """Bearing must always be in [0, 360)."""
        test_pairs = [
            ((0.0, 0.0), (1.0, 1.0)),
            ((51.5, -0.1), (48.8, 2.3)),
            ((-33.9, 151.2), (35.7, 139.7)),
        ]
        for p1, p2 in test_pairs:
            b = bearing(p1, p2)
            assert 0.0 <= b < 360.0, f"bearing({p1}, {p2}) = {b} out of range"


# ---------------------------------------------------------------------------
# bearing_delta() tests
# ---------------------------------------------------------------------------

class TestBearingDelta:
    """Verify absolute angular difference with wrap-around handling."""

    def test_no_change(self):
        """Same bearing → delta = 0."""
        assert bearing_delta(90.0, 90.0) == 0.0

    def test_right_angle(self):
        """90° turn → delta = 90."""
        assert abs(bearing_delta(0.0, 90.0) - 90.0) < 1e-9

    def test_u_turn(self):
        """180° turn → delta = 180."""
        assert abs(bearing_delta(0.0, 180.0) - 180.0) < 1e-9

    def test_wrap_around_small(self):
        """350° → 10° should be 20°, not 340°."""
        assert abs(bearing_delta(350.0, 10.0) - 20.0) < 1e-9

    def test_wrap_around_reverse(self):
        """10° → 350° should also be 20°."""
        assert abs(bearing_delta(10.0, 350.0) - 20.0) < 1e-9

    def test_result_always_in_0_180(self):
        """bearing_delta must always return a value in [0, 180]."""
        for b1 in range(0, 360, 30):
            for b2 in range(0, 360, 30):
                delta = bearing_delta(float(b1), float(b2))
                assert 0.0 <= delta <= 180.0, (
                    f"bearing_delta({b1}, {b2}) = {delta} out of [0, 180]"
                )


# ---------------------------------------------------------------------------
# compute_curvature() — straight line
# ---------------------------------------------------------------------------

class TestStraightLine:
    """A straight route should produce curvature ≈ 0."""

    def _make_straight_points(self, n: int, step: float = 0.01) -> list[tuple[float, float]]:
        """Generate n collinear points heading due north."""
        return [(float(i) * step, 0.0) for i in range(n)]

    def test_three_collinear_points(self):
        """Three collinear points → curvature < 0.01."""
        points = self._make_straight_points(3)
        # ~2.2 km for 0.02° latitude steps
        result = compute_curvature(points, length_m=2_200.0)
        assert result < 0.01, f"Expected near 0, got {result}"

    def test_ten_collinear_points(self):
        """Ten collinear points → curvature < 0.01."""
        points = self._make_straight_points(10)
        result = compute_curvature(points, length_m=11_000.0)
        assert result < 0.01, f"Expected near 0, got {result}"

    def test_very_long_straight_route(self):
        """Very long straight route (100 km) → curvature still ≈ 0."""
        # 100 points spaced ~1 km apart heading due north
        points = [(float(i) * 0.009, 0.0) for i in range(100)]
        result = compute_curvature(points, length_m=100_000.0)
        assert result < 0.01, f"Expected near 0 for long straight, got {result}"

    def test_straight_east_west(self):
        """Straight east-west route → curvature < 0.01."""
        points = [(0.0, float(i) * 0.01) for i in range(5)]
        result = compute_curvature(points, length_m=5_000.0)
        assert result < 0.01, f"Expected near 0 for E-W straight, got {result}"


# ---------------------------------------------------------------------------
# compute_curvature() — zigzag (high curvature)
# ---------------------------------------------------------------------------

class TestZigzag:
    """A synthetic zigzag route should produce curvature near 1.0."""

    def _make_zigzag_points(self, n_zags: int = 10) -> list[tuple[float, float]]:
        """
        Generate a zigzag pattern with sharp alternating left/right turns.

        Each segment is ~111 m (0.001° latitude ≈ 111 m).  The zigzag
        alternates between heading northeast and heading northwest, producing
        ~90° bearing changes at each vertex.
        """
        points: list[tuple[float, float]] = [(0.0, 0.0)]
        lat, lng = 0.0, 0.0
        for i in range(n_zags):
            # Alternate: step north-east then north-west
            if i % 2 == 0:
                lat += 0.001
                lng += 0.001
            else:
                lat += 0.001
                lng -= 0.001
            points.append((lat, lng))
        return points

    def test_zigzag_curvature_near_one(self):
        """Synthetic zigzag → curvature > 0.8."""
        points = self._make_zigzag_points(n_zags=20)
        # Each segment ≈ 157 m (diagonal of 0.001° × 0.001°), 20 segments ≈ 3.14 km
        length_m = 20 * 157.0
        result = compute_curvature(points, length_m=length_m)
        assert result > 0.8, f"Expected high curvature (> 0.8), got {result}"

    def test_zigzag_curvature_at_most_one(self):
        """Curvature is capped at 1.0 even for extreme zigzags."""
        points = self._make_zigzag_points(n_zags=50)
        # Use a very short length to force deg_per_km >> CURV_REF
        result = compute_curvature(points, length_m=100.0)
        assert result == 1.0, f"Expected curvature capped at 1.0, got {result}"

    def test_tight_switchbacks(self):
        """Tight 90° switchbacks over a short distance → curvature > 0.8."""
        # Build a route that turns 90° every ~100 m
        points = [
            (0.000, 0.000),
            (0.001, 0.000),  # heading north
            (0.001, 0.001),  # turn east
            (0.002, 0.001),  # turn north
            (0.002, 0.002),  # turn east
            (0.003, 0.002),  # turn north
            (0.003, 0.003),  # turn east
        ]
        # ~6 segments × ~111 m ≈ 666 m
        result = compute_curvature(points, length_m=666.0)
        assert result > 0.8, f"Expected high curvature for switchbacks, got {result}"


# ---------------------------------------------------------------------------
# compute_curvature() — edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge cases: single segment, zero length, result bounds."""

    def test_two_points_returns_zero(self):
        """Two points (single segment, no triples) → curvature = 0."""
        points = [(0.0, 0.0), (1.0, 0.0)]
        result = compute_curvature(points, length_m=111_000.0)
        assert result == 0.0

    def test_one_point_returns_zero(self):
        """Single point → curvature = 0."""
        result = compute_curvature([(0.0, 0.0)], length_m=1_000.0)
        assert result == 0.0

    def test_empty_points_returns_zero(self):
        """Empty point list → curvature = 0."""
        result = compute_curvature([], length_m=1_000.0)
        assert result == 0.0

    def test_zero_length_returns_zero(self):
        """length_m = 0 → curvature = 0 (division-by-zero guard)."""
        points = [(0.0, 0.0), (1.0, 0.0), (2.0, 0.0)]
        result = compute_curvature(points, length_m=0)
        assert result == 0.0

    def test_result_always_in_0_1_straight(self):
        """Straight route result is in [0, 1]."""
        points = [(float(i), 0.0) for i in range(5)]
        result = compute_curvature(points, length_m=500_000.0)
        assert 0.0 <= result <= 1.0

    def test_result_always_in_0_1_zigzag(self):
        """Zigzag route result is in [0, 1]."""
        points = [
            (0.0, 0.0), (0.001, 0.001), (0.002, 0.0),
            (0.003, 0.001), (0.004, 0.0),
        ]
        result = compute_curvature(points, length_m=500.0)
        assert 0.0 <= result <= 1.0

    def test_result_always_in_0_1_extreme(self):
        """Extreme curvature is capped at 1.0, never exceeds it."""
        # Many tight turns over a tiny distance
        points = [(float(i % 2) * 0.001, float(i // 2) * 0.001) for i in range(20)]
        result = compute_curvature(points, length_m=10.0)
        assert 0.0 <= result <= 1.0
