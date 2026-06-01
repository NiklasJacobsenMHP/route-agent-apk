"""
Unit tests for RouteScorer.score() — the weighted aggregator.

Validates:
- Total equals the dot product of weights and per-axis scores.
- Degraded list is populated when elevation/nature data are unavailable.
- ScoredCandidate contains all expected keys.
- Total is in [0, 1].

Requirements: R3.2
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights
from models import Candidate, LandUseResult, RouteSummary, ScoredCandidate, Span
from scorer import RouteScorer


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_candidate(
    points: list[tuple[float, float]] | None = None,
    length_m: int = 10000,
    spans: list[Span] | None = None,
) -> Candidate:
    """Create a minimal Candidate for testing."""
    if points is None:
        # A simple straight-ish route (3 points, minimal curvature)
        points = [(48.0, 8.0), (48.01, 8.01), (48.02, 8.02)]
    return Candidate(
        polyline="dummy_polyline",
        points=points,
        summary=RouteSummary(duration_s=600, length_m=length_m),
        spans=spans or [],
        actions=[],
    )


def _equal_weights() -> Weights:
    """Return equal weights (blend default)."""
    return Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRouteScorer:
    """Tests for RouteScorer.score()."""

    def test_total_equals_dot_product(self):
        """Total score equals the dot product of weights and per-axis scores."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = Weights(curvature=0.4, elevation=0.3, nature=0.2, street_quality=0.1)

        # Provide elevation data and nature results so nothing is degraded
        elevation_data = [100.0, 104.0, 108.0]  # some elevation change
        sample_results = [
            LandUseResult(items=[{"distance": 100}], is_available=True),
        ]

        result = scorer.score(
            candidate, weights,
            elevation_data=elevation_data,
            sample_results=sample_results,
        )

        # Manually compute expected dot product
        expected_total = (
            weights.curvature * result.scores["curvature"]
            + weights.elevation * result.scores["elevation"]
            + weights.nature * result.scores["nature"]
            + weights.street_quality * result.scores["street_quality"]
        )

        assert abs(result.scores["total"] - expected_total) < 1e-12

    def test_degraded_when_elevation_unavailable(self):
        """Degraded list includes 'elevation' when elevation_data is None."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(
            candidate, weights,
            elevation_data=None,
            sample_results=[LandUseResult(items=[], is_available=True)],
        )

        assert "elevation" in result.degraded
        assert result.scores["elevation"] == 0.5

    def test_degraded_when_nature_unavailable(self):
        """Degraded list includes 'nature' when sample_results is None."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(
            candidate, weights,
            elevation_data=[100.0, 100.0, 100.0],
            sample_results=None,
        )

        assert "nature" in result.degraded
        assert result.scores["nature"] == 0.5

    def test_degraded_both_unavailable(self):
        """Degraded list includes both axes when both are unavailable."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(
            candidate, weights,
            elevation_data=None,
            sample_results=None,
        )

        assert "elevation" in result.degraded
        assert "nature" in result.degraded
        assert result.scores["elevation"] == 0.5
        assert result.scores["nature"] == 0.5

    def test_degraded_empty_when_data_available(self):
        """Degraded list is empty when all data sources are available."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(
            candidate, weights,
            elevation_data=[100.0, 102.0, 104.0],
            sample_results=[LandUseResult(items=[{"distance": 50}], is_available=True)],
        )

        assert result.degraded == []

    def test_scored_candidate_contains_all_expected_keys(self):
        """ScoredCandidate.scores contains all expected keys."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(candidate, weights)

        expected_keys = {"curvature", "elevation", "nature", "street_quality", "total"}
        assert set(result.scores.keys()) == expected_keys

    def test_total_in_zero_one_range(self):
        """Total score is in [0, 1]."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(candidate, weights)

        assert 0.0 <= result.scores["total"] <= 1.0

    def test_total_in_range_with_high_scores(self):
        """Total stays in [0, 1] even with high per-axis scores."""
        # Create a very curvy route
        import math
        points = []
        for i in range(50):
            lat = 48.0 + 0.001 * math.sin(i * 0.5)
            lng = 8.0 + 0.001 * i
            points.append((lat, lng))

        candidate = _make_candidate(points=points, length_m=1000)
        # Use weights that emphasize curvature
        weights = Weights(curvature=0.7, elevation=0.1, nature=0.1, street_quality=0.1)

        # Provide high elevation data
        elevation_data = [float(i * 10) for i in range(50)]
        sample_results = [
            LandUseResult(items=[{"distance": 10}], is_available=True)
            for _ in range(5)
        ]

        scorer = RouteScorer()
        result = scorer.score(
            candidate, weights,
            elevation_data=elevation_data,
            sample_results=sample_results,
        )

        assert 0.0 <= result.scores["total"] <= 1.0

    def test_scored_candidate_preserves_candidate_reference(self):
        """ScoredCandidate.candidate is the same object that was scored."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        result = scorer.score(candidate, weights)

        assert result.candidate is candidate

    def test_nature_degraded_via_landuse_unavailable_sentinel(self):
        """Nature is degraded when all LandUseResults have is_available=False."""
        scorer = RouteScorer()
        candidate = _make_candidate()
        weights = _equal_weights()

        # All samples unavailable
        sample_results = [
            LandUseResult.unavailable(),
            LandUseResult.unavailable(),
        ]

        result = scorer.score(
            candidate, weights,
            elevation_data=[100.0, 100.0, 100.0],
            sample_results=sample_results,
        )

        assert "nature" in result.degraded
        assert result.scores["nature"] == 0.5

    def test_street_quality_with_penalized_spans(self):
        """Street quality is reduced when spans have penalized attributes."""
        spans = [
            Span(offset=0, length=5000, street_attributes=["motorway"]),
            Span(offset=10, length=5000, street_attributes=[]),
        ]
        candidate = _make_candidate(spans=spans, length_m=10000)
        weights = Weights(curvature=0.0, elevation=0.0, nature=0.0, street_quality=1.0)

        scorer = RouteScorer()
        result = scorer.score(
            candidate, weights,
            elevation_data=[100.0, 100.0, 100.0],
            sample_results=[LandUseResult(items=[], is_available=True)],
        )

        # 50% motorway → street_quality = 0.5
        assert abs(result.scores["street_quality"] - 0.5) < 1e-9
        # Total should equal street_quality since weight is 1.0 for that axis
        assert abs(result.scores["total"] - 0.5) < 1e-9
