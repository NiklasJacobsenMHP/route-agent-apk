"""
Unit tests for polyline_decoder module.

Validates:
  - Decoding a known HERE Flexible Polyline sample produces the expected (lat, lng) tuples (R3.1)
  - Round-trip fidelity: decode → re-encode matches the original encoded string (R3.1, R5.2)
  - decode_into_candidate populates Candidate.points from Candidate.polyline (R3.1)
  - Decoding an empty string raises ValueError
  - Decoding an invalid string raises ValueError
  - Encoding an empty list raises ValueError

Requirements: R3.1, R5.2
Design reference: Data Models / Scoring model
"""

from __future__ import annotations

import sys
import os

import pytest

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from polyline_decoder import decode, encode, decode_into_candidate, concat_section_polylines
from models import Action, Candidate, RouteSummary, Span


# ---------------------------------------------------------------------------
# Known sample fixture
# ---------------------------------------------------------------------------

# This encoded string was produced by flexpolyline.encode() from the coordinates
# below, using the default precision=5.  It is the canonical round-trip reference.
#
# Coordinates represent a short stretch near Frankfurt, Germany — the same set
# used in the official flexpolyline README examples.
KNOWN_ENCODED = "BFoz5xJ67i1B1B7PzIhaxL7Y"
KNOWN_POINTS: list[tuple[float, float]] = [
    (50.10228, 8.69821),
    (50.10201, 8.69567),
    (50.10063, 8.69150),
    (50.09878, 8.68752),
]

# Tolerance for floating-point comparison after decode (precision=5 → ±0.000005°)
LAT_LNG_TOLERANCE = 1e-4


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_candidate(polyline: str) -> Candidate:
    """Build a minimal Candidate with the given polyline and empty points."""
    return Candidate(
        polyline=polyline,
        points=[],
        summary=RouteSummary(duration_s=3600, length_m=100_000),
        spans=[],
        actions=[],
    )


# ---------------------------------------------------------------------------
# decode() — known sample
# ---------------------------------------------------------------------------

class TestDecodeKnownSample:
    """Decode a known encoded string and assert expected coordinate values."""

    def test_decode_returns_correct_number_of_points(self):
        """Decoding the known sample must return exactly 4 points."""
        points = decode(KNOWN_ENCODED)
        assert len(points) == 4

    def test_decode_returns_list_of_tuples(self):
        """decode() must return a list of 2-tuples."""
        points = decode(KNOWN_ENCODED)
        for pt in points:
            assert isinstance(pt, tuple)
            assert len(pt) == 2

    def test_decode_first_point_lat(self):
        """First decoded point latitude matches expected value within tolerance."""
        points = decode(KNOWN_ENCODED)
        assert abs(points[0][0] - KNOWN_POINTS[0][0]) < LAT_LNG_TOLERANCE

    def test_decode_first_point_lng(self):
        """First decoded point longitude matches expected value within tolerance."""
        points = decode(KNOWN_ENCODED)
        assert abs(points[0][1] - KNOWN_POINTS[0][1]) < LAT_LNG_TOLERANCE

    def test_decode_last_point_lat(self):
        """Last decoded point latitude matches expected value within tolerance."""
        points = decode(KNOWN_ENCODED)
        assert abs(points[-1][0] - KNOWN_POINTS[-1][0]) < LAT_LNG_TOLERANCE

    def test_decode_last_point_lng(self):
        """Last decoded point longitude matches expected value within tolerance."""
        points = decode(KNOWN_ENCODED)
        assert abs(points[-1][1] - KNOWN_POINTS[-1][1]) < LAT_LNG_TOLERANCE

    def test_decode_all_points_match(self):
        """All decoded points match the expected coordinates within tolerance."""
        points = decode(KNOWN_ENCODED)
        assert len(points) == len(KNOWN_POINTS)
        for decoded_pt, expected_pt in zip(points, KNOWN_POINTS):
            assert abs(decoded_pt[0] - expected_pt[0]) < LAT_LNG_TOLERANCE, (
                f"lat mismatch: {decoded_pt[0]} vs {expected_pt[0]}"
            )
            assert abs(decoded_pt[1] - expected_pt[1]) < LAT_LNG_TOLERANCE, (
                f"lng mismatch: {decoded_pt[1]} vs {expected_pt[1]}"
            )

    def test_decode_strips_third_dimension(self):
        """decode() returns only (lat, lng) 2-tuples even for 3D-encoded polylines."""
        import flexpolyline
        # Encode with elevation dimension
        coords_3d = [(50.10228, 8.69821, 100.0), (50.10201, 8.69567, 110.0)]
        encoded_3d = flexpolyline.encode(
            coords_3d,
            third_dim=flexpolyline.ELEVATION,
            third_dim_precision=0,
        )
        points = decode(encoded_3d)
        for pt in points:
            assert len(pt) == 2, "Expected 2-tuple, got 3-tuple with elevation"


# ---------------------------------------------------------------------------
# Round-trip fidelity
# ---------------------------------------------------------------------------

class TestRoundTrip:
    """Assert decode → re-encode matches the original encoded string."""

    def test_round_trip_known_sample(self):
        """decode then encode of the known sample must reproduce the original string."""
        points = decode(KNOWN_ENCODED)
        re_encoded = encode(points)
        assert re_encoded == KNOWN_ENCODED, (
            f"Round-trip failed: original={KNOWN_ENCODED!r}, re-encoded={re_encoded!r}"
        )

    def test_round_trip_single_point(self):
        """A single-point polyline survives a decode → encode round-trip."""
        import flexpolyline
        original = flexpolyline.encode([(48.1351, 11.5820)])
        points = decode(original)
        re_encoded = encode(points)
        assert re_encoded == original

    def test_round_trip_long_route(self):
        """A longer route (10 points) survives a decode → encode round-trip."""
        import flexpolyline
        coords = [
            (48.1351 + i * 0.01, 11.5820 + i * 0.01)
            for i in range(10)
        ]
        original = flexpolyline.encode(coords)
        points = decode(original)
        re_encoded = encode(points)
        assert re_encoded == original

    def test_encode_then_decode_preserves_coordinates(self):
        """encode then decode preserves coordinates within floating-point precision."""
        original_points = [
            (52.5308, 13.3847),
            (51.5074, -0.1278),
            (48.8566, 2.3522),
        ]
        encoded = encode(original_points)
        decoded = decode(encoded)
        assert len(decoded) == len(original_points)
        for decoded_pt, original_pt in zip(decoded, original_points):
            assert abs(decoded_pt[0] - original_pt[0]) < LAT_LNG_TOLERANCE
            assert abs(decoded_pt[1] - original_pt[1]) < LAT_LNG_TOLERANCE


# ---------------------------------------------------------------------------
# decode_into_candidate()
# ---------------------------------------------------------------------------

class TestDecodeIntoCandidate:
    """Assert decode_into_candidate populates Candidate.points correctly."""

    def test_points_populated_from_polyline(self):
        """decode_into_candidate must populate points from the polyline field."""
        candidate = _make_candidate(KNOWN_ENCODED)
        result = decode_into_candidate(candidate)
        assert len(result.points) == 4

    def test_points_are_lat_lng_tuples(self):
        """Populated points must be (lat, lng) 2-tuples."""
        candidate = _make_candidate(KNOWN_ENCODED)
        result = decode_into_candidate(candidate)
        for pt in result.points:
            assert isinstance(pt, tuple)
            assert len(pt) == 2

    def test_points_match_expected_coordinates(self):
        """Populated points must match the expected decoded coordinates."""
        candidate = _make_candidate(KNOWN_ENCODED)
        result = decode_into_candidate(candidate)
        for decoded_pt, expected_pt in zip(result.points, KNOWN_POINTS):
            assert abs(decoded_pt[0] - expected_pt[0]) < LAT_LNG_TOLERANCE
            assert abs(decoded_pt[1] - expected_pt[1]) < LAT_LNG_TOLERANCE

    def test_polyline_field_unchanged(self):
        """The polyline field on the returned Candidate must be byte-identical (R5.2)."""
        candidate = _make_candidate(KNOWN_ENCODED)
        result = decode_into_candidate(candidate)
        assert result.polyline == KNOWN_ENCODED
        assert result.polyline is candidate.polyline  # same string object

    def test_original_candidate_not_mutated(self):
        """decode_into_candidate must not mutate the input Candidate."""
        candidate = _make_candidate(KNOWN_ENCODED)
        original_points = candidate.points  # empty list
        decode_into_candidate(candidate)
        assert candidate.points is original_points
        assert candidate.points == []

    def test_other_fields_preserved(self):
        """Summary, spans, and actions are preserved on the returned Candidate."""
        span = Span(offset=0, length=5000, names=[], street_attributes=["motorway"])
        action = Action(action="depart", duration=0, length=0, instruction="Go", offset=0)
        candidate = Candidate(
            polyline=KNOWN_ENCODED,
            points=[],
            summary=RouteSummary(duration_s=7200, length_m=200_000),
            spans=[span],
            actions=[action],
        )
        result = decode_into_candidate(candidate)
        assert result.summary.duration_s == 7200
        assert result.summary.length_m == 200_000
        assert result.spans == [span]
        assert result.actions == [action]

    def test_empty_points_before_decode(self):
        """Candidate.points starts empty and is populated after decode_into_candidate."""
        candidate = _make_candidate(KNOWN_ENCODED)
        assert candidate.points == []
        result = decode_into_candidate(candidate)
        assert len(result.points) > 0


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------

class TestErrorHandling:
    """Assert clear errors are raised for invalid inputs."""

    def test_decode_empty_string_raises_value_error(self):
        """decode('') must raise ValueError."""
        with pytest.raises(ValueError, match="empty"):
            decode("")

    def test_decode_whitespace_only_raises_value_error(self):
        """decode('   ') must raise ValueError."""
        with pytest.raises(ValueError, match="empty"):
            decode("   ")

    def test_decode_invalid_string_raises_value_error(self):
        """decode() must raise ValueError for a non-polyline string."""
        with pytest.raises(ValueError):
            decode("this is not a valid polyline!!!")

    def test_decode_into_candidate_invalid_polyline_raises_value_error(self):
        """decode_into_candidate raises ValueError when the polyline is invalid."""
        candidate = _make_candidate("not-a-valid-polyline")
        with pytest.raises(ValueError):
            decode_into_candidate(candidate)

    def test_encode_empty_list_raises_value_error(self):
        """encode([]) must raise ValueError."""
        with pytest.raises(ValueError, match="empty"):
            encode([])


class TestConcatSectionPolylines:
    """Joining one polyline per HERE route section into a single continuous line."""

    def test_single_polyline_is_passed_through_unchanged(self):
        """A one-element list must return the input string byte-for-byte (R5.2)."""
        import flexpolyline

        encoded = flexpolyline.encode([(48.0, 8.0), (48.1, 8.1)])
        assert concat_section_polylines([encoded]) == encoded

    def test_empty_strings_are_ignored_alongside_real_sections(self):
        """Blank section polylines are skipped, not treated as content."""
        import flexpolyline

        encoded = flexpolyline.encode([(48.0, 8.0), (48.1, 8.1)])
        # A single real section + blanks → still byte-for-byte passthrough.
        assert concat_section_polylines(["", encoded, "  "]) == encoded

    def test_two_sections_are_joined_and_junction_deduped(self):
        """Contiguous sections join into one line with the shared point de-duped."""
        import flexpolyline

        sec_a = [(48.00, 8.00), (48.05, 8.05), (48.10, 8.10)]
        sec_b = [(48.10, 8.10), (48.15, 8.20), (48.20, 8.30)]  # shares junction
        joined = concat_section_polylines([
            flexpolyline.encode(sec_a),
            flexpolyline.encode(sec_b),
        ])

        points = decode(joined)
        assert len(points) == 5  # 3 + 3 - 1 shared junction
        assert points[0] == pytest.approx(sec_a[0])
        assert points[-1] == pytest.approx(sec_b[-1])

    def test_sections_without_shared_junction_keep_all_points(self):
        """If sections do not share a junction, no point is dropped."""
        import flexpolyline

        sec_a = [(48.00, 8.00), (48.05, 8.05)]
        sec_b = [(48.50, 9.00), (48.60, 9.10)]
        joined = concat_section_polylines([
            flexpolyline.encode(sec_a),
            flexpolyline.encode(sec_b),
        ])
        assert len(decode(joined)) == 4

    def test_third_dimension_is_preserved(self):
        """Elevation (3D) sections re-encode with the third dimension intact."""
        import flexpolyline

        sec_a = [(48.0, 8.0, 100.0), (48.1, 8.1, 150.0)]
        sec_b = [(48.1, 8.1, 150.0), (48.2, 8.2, 200.0)]
        joined = concat_section_polylines([
            flexpolyline.encode(sec_a, third_dim=flexpolyline.ELEVATION),
            flexpolyline.encode(sec_b, third_dim=flexpolyline.ELEVATION),
        ])

        assert flexpolyline.get_third_dimension(joined) == flexpolyline.ELEVATION
        raw = flexpolyline.decode(joined)
        assert len(raw) == 3
        assert raw[-1] == pytest.approx((48.2, 8.2, 200.0))

    def test_empty_list_raises_value_error(self):
        """An empty list (or only-blank strings) must raise ValueError."""
        with pytest.raises(ValueError, match="empty"):
            concat_section_polylines([])
        with pytest.raises(ValueError, match="empty"):
            concat_section_polylines(["", "   "])
