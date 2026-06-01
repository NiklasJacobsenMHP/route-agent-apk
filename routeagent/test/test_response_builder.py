"""
Unit tests for ResponseBuilder.

Validates:
- Polyline in response is byte-identical to input (R5.2).
- All required fields are present in the output.
- partial_response_blocked is false for valid input.
- Error response with partial_response_blocked=true when polyline is missing.
- Instructions are mapped from actions.
- Shaping block contains correct intent, weights, scores, iterations, degraded.

Requirements: R5.1, R5.2, R5.4
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights
from models import Action, Candidate, Intent, RouteSummary, ScoredCandidate, Span
from response_builder import ResponseBuilder


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# A real HERE flexible polyline sample (byte-for-byte preservation matters)
_SAMPLE_POLYLINE = "BFoz5xJ67i1B1B7PzIhaxL7Y"


def _make_intent(
    kind: str = "fun",
    assumed_default: bool = False,
) -> Intent:
    """Create a test Intent."""
    weights = Weights(curvature=0.55, elevation=0.45, nature=0.0, street_quality=0.0)
    return Intent(kind=kind, weights=weights, assumed_default=assumed_default)


def _make_scored_candidate(
    polyline: str = _SAMPLE_POLYLINE,
    length_m: int = 12500,
    duration_s: int = 840,
    actions: list[Action] | None = None,
    degraded: list[str] | None = None,
) -> ScoredCandidate:
    """Create a minimal ScoredCandidate for testing."""
    if actions is None:
        actions = [
            Action(action="depart", duration=0, length=0, instruction="Head north on B500", offset=0),
            Action(action="turn", duration=30, length=1840, instruction="Turn left onto B500", offset=5),
            Action(action="arrive", duration=0, length=500, instruction="Arrive at destination", offset=20),
        ]
    if degraded is None:
        degraded = []

    candidate = Candidate(
        polyline=polyline,
        points=[(48.0, 8.0), (48.01, 8.01), (48.02, 8.02)],
        summary=RouteSummary(duration_s=duration_s, length_m=length_m),
        spans=[],
        actions=actions,
    )

    scores = {
        "curvature": 0.82,
        "elevation": 0.6,
        "nature": 0.5,
        "street_quality": 0.7,
        "total": 0.71,
    }

    return ScoredCandidate(candidate=candidate, scores=scores, degraded=degraded)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestResponseBuilderPolyline:
    """Tests for polyline byte-for-byte pass-through (R5.2)."""

    def test_polyline_byte_identical(self):
        """Response polyline is byte-identical to the input polyline."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline=_SAMPLE_POLYLINE)
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["route"]["polyline"] is scored.candidate.polyline
        assert result["route"]["polyline"] == _SAMPLE_POLYLINE

    def test_polyline_with_special_characters(self):
        """Polyline with special characters is preserved byte-for-byte."""
        special_polyline = "BFoz5xJ67i1B1B7PzIhaxL7Y_-~!@#$%"
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline=special_polyline)
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["route"]["polyline"] == special_polyline


class TestResponseBuilderRequiredFields:
    """Tests for required fields in the output contract."""

    def test_all_required_fields_present(self):
        """All required top-level and nested fields are present."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Top-level keys
        assert "route" in result
        assert "shaping" in result
        assert "instructions" in result
        assert "partial_response_blocked" in result

        # Route sub-keys
        assert "polyline" in result["route"]
        assert "waypoints" in result["route"]
        assert "summary" in result["route"]

        # Summary sub-keys
        assert "distance_m" in result["route"]["summary"]
        assert "duration_s" in result["route"]["summary"]

        # Shaping sub-keys
        assert "intent" in result["shaping"]
        assert "assumed_default" in result["shaping"]
        assert "weights" in result["shaping"]
        assert "scores" in result["shaping"]
        assert "iterations" in result["shaping"]
        assert "degraded" in result["shaping"]
        assert "rationale" in result["shaping"]

    def test_partial_response_blocked_false_for_valid_input(self):
        """partial_response_blocked is false for valid input."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["partial_response_blocked"] is False


class TestResponseBuilderErrorHandling:
    """Tests for error responses when required fields are absent (R5.4)."""

    def test_error_when_polyline_missing(self):
        """Returns error response with partial_response_blocked=true when polyline is empty."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline="")
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["partial_response_blocked"] is True
        assert result["error"] == "missing_required_field"
        assert "polyline" in result["missing_field"]
        # Must NOT contain route/shaping/instructions (no partial object)
        assert "route" not in result
        assert "shaping" not in result
        assert "instructions" not in result

    def test_error_when_summary_missing(self):
        """Returns error response when summary is None."""
        builder = ResponseBuilder()
        candidate = Candidate(
            polyline=_SAMPLE_POLYLINE,
            points=[(48.0, 8.0)],
            summary=None,
            spans=[],
            actions=[],
        )
        scored = ScoredCandidate(
            candidate=candidate,
            scores={"curvature": 0.5, "elevation": 0.5, "nature": 0.5, "street_quality": 0.5, "total": 0.5},
            degraded=[],
        )
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["partial_response_blocked"] is True
        assert result["error"] == "missing_required_field"
        assert "summary" in result["missing_field"]

    def test_error_response_never_partial(self):
        """Error response never contains partial route data."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline="")
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Only error-related keys should be present
        allowed_keys = {"error", "message", "missing_field", "partial_response_blocked"}
        assert set(result.keys()) <= allowed_keys


class TestResponseBuilderInstructions:
    """Tests for mapping HERE actions to instructions."""

    def test_instructions_mapped_from_actions(self):
        """Instructions list is populated from HERE actions."""
        builder = ResponseBuilder()
        actions = [
            Action(action="depart", duration=0, length=0, instruction="Head north on B500", offset=0),
            Action(action="turn", duration=30, length=1840, instruction="Turn left onto B500", offset=5),
            Action(action="arrive", duration=0, length=500, instruction="Arrive at destination", offset=20),
        ]
        scored = _make_scored_candidate(actions=actions)
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        instructions = result["instructions"]
        assert len(instructions) == 3

        # First instruction (depart)
        assert instructions[0]["action"] == "depart"
        assert instructions[0]["offset_m"] == 0

        # Second instruction (turn)
        assert instructions[1]["action"] == "turn"
        assert instructions[1]["direction"] == "left"
        assert instructions[1]["road"] == "B500"
        assert instructions[1]["offset_m"] == 0  # cumulative after depart (length=0)

        # Third instruction (arrive)
        assert instructions[2]["action"] == "arrive"
        assert instructions[2]["offset_m"] == 1840  # cumulative after turn (length=1840)

    def test_instructions_empty_when_no_actions(self):
        """Instructions list is empty when candidate has no actions."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(actions=[])
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["instructions"] == []

    def test_instruction_direction_extraction(self):
        """Direction is extracted from instruction text."""
        builder = ResponseBuilder()
        actions = [
            Action(action="turn", duration=10, length=500, instruction="Turn right onto Main St", offset=0),
        ]
        scored = _make_scored_candidate(actions=actions)
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["instructions"][0]["direction"] == "right"
        assert result["instructions"][0]["road"] == "Main St"


class TestResponseBuilderShaping:
    """Tests for the shaping block."""

    def test_shaping_intent(self):
        """Shaping block contains the correct intent."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent(kind="scenic")

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["intent"] == "scenic"

    def test_shaping_assumed_default(self):
        """Shaping block contains assumed_default flag."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent(assumed_default=True)

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["assumed_default"] is True

    def test_shaping_weights(self):
        """Shaping block contains the correct weight vector."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()  # curvature=0.55, elevation=0.45, nature=0.0, street_quality=0.0

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        weights = result["shaping"]["weights"]
        assert weights["curvature"] == 0.55
        assert weights["elevation"] == 0.45
        assert weights["nature"] == 0.0
        assert weights["street_quality"] == 0.0

    def test_shaping_scores(self):
        """Shaping block contains per-axis scores and total."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        scores = result["shaping"]["scores"]
        assert scores["curvature"] == 0.82
        assert scores["elevation"] == 0.6
        assert scores["nature"] == 0.5
        assert scores["street_quality"] == 0.7
        assert scores["total"] == 0.71

    def test_shaping_iterations(self):
        """Shaping block contains the correct iteration count."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=2,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["iterations"] == 2

    def test_shaping_degraded(self):
        """Shaping block contains the degraded axes list."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(degraded=["nature", "elevation"])
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["degraded"] == ["nature", "elevation"]

    def test_shaping_rationale_empty_string(self):
        """Rationale is an empty string (task 5.2 will add LLM call)."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["rationale"] == ""


class TestResponseBuilderWaypoints:
    """Tests for waypoint assembly."""

    def test_waypoints_origin_and_destination(self):
        """Waypoints include origin and destination."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        waypoints = result["route"]["waypoints"]
        assert len(waypoints) == 2
        assert waypoints[0] == {"lat": 48.0, "lng": 8.0, "type": "origin"}
        assert waypoints[1] == {"lat": 48.02, "lng": 8.02, "type": "destination"}

    def test_waypoints_with_via_points(self):
        """Waypoints include via points between origin and destination."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
            via_points=["48.01,8.01", "48.015,8.015"],
        )

        waypoints = result["route"]["waypoints"]
        assert len(waypoints) == 4
        assert waypoints[0]["type"] == "origin"
        assert waypoints[1] == {"lat": 48.01, "lng": 8.01, "type": "via"}
        assert waypoints[2] == {"lat": 48.015, "lng": 8.015, "type": "via"}
        assert waypoints[3]["type"] == "destination"

    def test_summary_values(self):
        """Route summary contains correct distance and duration."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(length_m=12500, duration_s=840)
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["route"]["summary"]["distance_m"] == 12500
        assert result["route"]["summary"]["duration_s"] == 840
