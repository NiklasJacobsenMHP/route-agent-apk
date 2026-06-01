"""
Unit tests for compute_street_quality in scorer.py.

Requirements: R3.1
Design reference: Data Models / Scoring model (Street quality)
"""

from __future__ import annotations

import pytest

from models import Span
from scorer import compute_street_quality


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _span(length: int | None, *attrs: str) -> Span:
    """Convenience factory for Span objects."""
    return Span(offset=0, length=length, street_attributes=list(attrs))


# ---------------------------------------------------------------------------
# Basic cases
# ---------------------------------------------------------------------------

class TestAllMotorway:
    """All spans are motorway-class → score should be 0.0."""

    def test_single_motorway_span(self) -> None:
        spans = [_span(1000, "motorway")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.0)

    def test_single_controlled_access_span(self) -> None:
        spans = [_span(500, "controlledAccess")]
        assert compute_street_quality(spans, 500.0) == pytest.approx(0.0)

    def test_single_tunnel_span(self) -> None:
        spans = [_span(200, "tunnel")]
        assert compute_street_quality(spans, 200.0) == pytest.approx(0.0)

    def test_multiple_penalized_spans_fill_route(self) -> None:
        spans = [_span(600, "motorway"), _span(400, "controlledAccess")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.0)

    def test_span_with_multiple_penalized_attrs(self) -> None:
        # A span tagged with both motorway and controlledAccess is still one span.
        spans = [_span(1000, "motorway", "controlledAccess")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.0)


class TestNoMotorway:
    """No penalized spans → score should be 1.0."""

    def test_single_normal_span(self) -> None:
        spans = [_span(1000)]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(1.0)

    def test_multiple_normal_spans(self) -> None:
        spans = [_span(300), _span(700, "residential")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(1.0)

    def test_unrecognized_attribute_not_penalized(self) -> None:
        spans = [_span(1000, "residential", "urban")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(1.0)


class TestMixedSpans:
    """Mixed spans → score proportional to non-motorway fraction."""

    def test_half_motorway(self) -> None:
        spans = [_span(500, "motorway"), _span(500)]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.5)

    def test_quarter_motorway(self) -> None:
        spans = [_span(250, "motorway"), _span(750)]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.75)

    def test_three_quarters_motorway(self) -> None:
        spans = [_span(750, "controlledAccess"), _span(250)]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.25)

    def test_tunnel_mixed_with_normal(self) -> None:
        spans = [_span(100, "tunnel"), _span(400)]
        assert compute_street_quality(spans, 500.0) == pytest.approx(0.8)

    def test_multiple_penalized_types_mixed(self) -> None:
        # 200 motorway + 300 tunnel = 500 penalized out of 1000
        spans = [_span(200, "motorway"), _span(300, "tunnel"), _span(500)]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.5)


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEmptySpans:
    """Empty spans list → assume good quality, return 1.0."""

    def test_empty_list(self) -> None:
        assert compute_street_quality([], 1000.0) == pytest.approx(1.0)

    def test_empty_list_zero_length(self) -> None:
        assert compute_street_quality([], 0.0) == pytest.approx(1.0)


class TestZeroTotalLength:
    """Total length of 0 → return 1.0 (avoid division by zero)."""

    def test_zero_length_with_spans(self) -> None:
        spans = [_span(0, "motorway")]
        assert compute_street_quality(spans, 0.0) == pytest.approx(1.0)

    def test_negative_length_treated_as_zero(self) -> None:
        # Negative total_length_m is nonsensical; treated as ≤ 0 → 1.0.
        spans = [_span(100, "motorway")]
        assert compute_street_quality(spans, -1.0) == pytest.approx(1.0)


class TestNoneLengthSpans:
    """Spans with length=None are treated as 0 metres (no contribution)."""

    def test_none_length_penalized_span_ignored(self) -> None:
        # A motorway span with no length data should not penalize the score.
        spans = [_span(None, "motorway"), _span(1000)]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(1.0)

    def test_none_length_normal_span_ignored(self) -> None:
        spans = [_span(None), _span(500, "motorway")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(0.5)

    def test_all_none_length_spans(self) -> None:
        spans = [_span(None, "motorway"), _span(None, "tunnel")]
        assert compute_street_quality(spans, 1000.0) == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# Result always in [0, 1]
# ---------------------------------------------------------------------------

class TestResultBounds:
    """Result is always clamped to [0.0, 1.0]."""

    def test_result_not_below_zero(self) -> None:
        # Penalized length exceeds total_length_m (malformed data) → clamp to 0.
        spans = [_span(2000, "motorway")]
        result = compute_street_quality(spans, 1000.0)
        assert result >= 0.0

    def test_result_not_above_one(self) -> None:
        spans = [_span(0)]
        result = compute_street_quality(spans, 1000.0)
        assert result <= 1.0

    @pytest.mark.parametrize("penalized,total", [
        (0, 1000),
        (250, 1000),
        (500, 1000),
        (750, 1000),
        (1000, 1000),
    ])
    def test_parametrized_bounds(self, penalized: int, total: int) -> None:
        spans = [_span(penalized, "motorway"), _span(total - penalized)]
        result = compute_street_quality(spans, float(total))
        assert 0.0 <= result <= 1.0
