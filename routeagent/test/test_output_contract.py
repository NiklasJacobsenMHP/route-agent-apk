"""
Integration-level schema validation tests for the Route Shaping Agent output contract.

Validates the complete output structure produced by ResponseBuilder, asserting:
- All required top-level and nested fields are present with correct types.
- `partial_response_blocked` is present and boolean.
- `degraded` is a list.
- `assumed_default` is boolean.
- Polyline in the response is byte-identical to the HERE source (R5.2).
- `shaping.rationale` contains between 1 and 3 sentences (R5.3).
- When `degraded` is non-empty AND rationale is non-empty, the rationale string
  contains a mention of each degraded axis (R3.3, R3.4).

Requirements: R3.3, R3.4, R5.1, R5.2, R5.3, R5.4
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from config import Weights
from models import Action, Candidate, Intent, RouteSummary, ScoredCandidate
from response_builder import ResponseBuilder, _split_sentences


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# A realistic HERE flexible polyline (byte-for-byte preservation matters)
_HERE_POLYLINE = "BFoz5xJ67i1B1B7PzIhaxL7Y"


def _make_intent(
    kind: str = "fun",
    assumed_default: bool = False,
) -> Intent:
    """Create a test Intent with valid weights."""
    weights = Weights(curvature=0.55, elevation=0.45, nature=0.0, street_quality=0.0)
    return Intent(kind=kind, weights=weights, assumed_default=assumed_default)


def _make_scored_candidate(
    polyline: str = _HERE_POLYLINE,
    degraded: list[str] | None = None,
) -> ScoredCandidate:
    """Create a fully-populated ScoredCandidate for integration testing."""
    if degraded is None:
        degraded = []

    candidate = Candidate(
        polyline=polyline,
        points=[(48.0, 8.0), (48.005, 8.005), (48.01, 8.01), (48.02, 8.02)],
        summary=RouteSummary(duration_s=840, length_m=12500),
        spans=[],
        actions=[
            Action(action="depart", duration=0, length=0, instruction="Head north on B500", offset=0),
            Action(action="turn", duration=30, length=1840, instruction="Turn left onto Schwarzwaldhochstrasse", offset=5),
            Action(action="arrive", duration=0, length=500, instruction="Arrive at destination", offset=20),
        ],
    )

    scores = {
        "curvature": 0.82,
        "elevation": 0.60,
        "nature": 0.50,
        "street_quality": 0.70,
        "total": 0.71,
    }

    return ScoredCandidate(candidate=candidate, scores=scores, degraded=degraded)


def _make_mock_llm(response_text: str):
    """Create a mock LLM callable that returns the given text."""
    async def mock_llm(prompt: str) -> str:
        return response_text

    return mock_llm


# ---------------------------------------------------------------------------
# Tests: Required fields presence (R5.1)
# ---------------------------------------------------------------------------


class TestOutputContractRequiredFields:
    """Assert all required fields are present in the output contract."""

    def test_top_level_keys_present(self):
        """All top-level keys are present: route, shaping, instructions, partial_response_blocked."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        required_top_level = {"route", "shaping", "instructions", "partial_response_blocked"}
        assert required_top_level.issubset(set(result.keys()))

    def test_route_sub_fields_present(self):
        """Route contains polyline (str), waypoints (list), and summary (dict)."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        route = result["route"]
        assert "polyline" in route
        assert isinstance(route["polyline"], str)
        assert "waypoints" in route
        assert isinstance(route["waypoints"], list)
        assert "summary" in route
        assert isinstance(route["summary"], dict)

    def test_waypoints_structure(self):
        """Each waypoint is a dict with lat (float), lng (float), and type (str)."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
            via_points=["48.01,8.01"],
        )

        waypoints = result["route"]["waypoints"]
        assert len(waypoints) >= 2  # at least origin + destination

        for wp in waypoints:
            assert isinstance(wp, dict)
            assert "lat" in wp and isinstance(wp["lat"], float)
            assert "lng" in wp and isinstance(wp["lng"], float)
            assert "type" in wp and isinstance(wp["type"], str)
            assert wp["type"] in {"origin", "via", "destination"}

    def test_summary_sub_fields(self):
        """Summary contains distance_m and duration_s as numeric values."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        summary = result["route"]["summary"]
        assert "distance_m" in summary
        assert "duration_s" in summary
        assert isinstance(summary["distance_m"], (int, float))
        assert isinstance(summary["duration_s"], (int, float))

    def test_shaping_sub_fields_present(self):
        """Shaping block contains all required sub-fields with correct types."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(kind="scenic"),
            iterations=2,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        shaping = result["shaping"]

        # intent: str in {scenic, fun, blend}
        assert "intent" in shaping
        assert isinstance(shaping["intent"], str)
        assert shaping["intent"] in {"scenic", "fun", "blend"}

        # assumed_default: bool
        assert "assumed_default" in shaping
        assert isinstance(shaping["assumed_default"], bool)

        # weights: dict with 4 float keys summing to 1.0
        assert "weights" in shaping
        assert isinstance(shaping["weights"], dict)
        weight_keys = {"curvature", "elevation", "nature", "street_quality"}
        assert weight_keys == set(shaping["weights"].keys())
        for k in weight_keys:
            assert isinstance(shaping["weights"][k], float)
        assert abs(sum(shaping["weights"].values()) - 1.0) < 1e-9

        # scores: dict with 5 keys including total
        assert "scores" in shaping
        assert isinstance(shaping["scores"], dict)
        score_keys = {"curvature", "elevation", "nature", "street_quality", "total"}
        assert score_keys == set(shaping["scores"].keys())
        for k in score_keys:
            assert isinstance(shaping["scores"][k], float)

        # iterations: int >= 0
        assert "iterations" in shaping
        assert isinstance(shaping["iterations"], int)
        assert shaping["iterations"] >= 0

        # degraded: list
        assert "degraded" in shaping
        assert isinstance(shaping["degraded"], list)

        # rationale: str
        assert "rationale" in shaping
        assert isinstance(shaping["rationale"], str)


# ---------------------------------------------------------------------------
# Tests: Type assertions (R5.1, R5.4)
# ---------------------------------------------------------------------------


class TestOutputContractTypes:
    """Assert specific type constraints on key fields."""

    def test_partial_response_blocked_is_boolean(self):
        """`partial_response_blocked` is present and boolean."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert "partial_response_blocked" in result
        assert isinstance(result["partial_response_blocked"], bool)
        assert result["partial_response_blocked"] is False

    def test_partial_response_blocked_true_on_error(self):
        """`partial_response_blocked` is True in error responses."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline="")  # triggers error
        result = builder.build(
            scored=scored,
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert isinstance(result["partial_response_blocked"], bool)
        assert result["partial_response_blocked"] is True

    def test_degraded_is_list(self):
        """`degraded` is a list."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(degraded=["elevation", "nature"]),
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert isinstance(result["shaping"]["degraded"], list)

    def test_degraded_empty_is_list(self):
        """`degraded` is a list even when empty."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(degraded=[]),
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert isinstance(result["shaping"]["degraded"], list)
        assert result["shaping"]["degraded"] == []

    def test_assumed_default_is_boolean_false(self):
        """`assumed_default` is boolean when False."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(assumed_default=False),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert isinstance(result["shaping"]["assumed_default"], bool)
        assert result["shaping"]["assumed_default"] is False

    def test_assumed_default_is_boolean_true(self):
        """`assumed_default` is boolean when True."""
        builder = ResponseBuilder()
        result = builder.build(
            scored=_make_scored_candidate(),
            intent=_make_intent(assumed_default=True),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert isinstance(result["shaping"]["assumed_default"], bool)
        assert result["shaping"]["assumed_default"] is True


# ---------------------------------------------------------------------------
# Tests: Polyline pass-through (R5.2)
# ---------------------------------------------------------------------------


class TestOutputContractPolylinePassThrough:
    """Assert polyline in response is byte-identical to the HERE source."""

    def test_polyline_byte_identical_to_here_source(self):
        """Polyline in the response is byte-identical to the HERE source polyline."""
        here_source_polyline = _HERE_POLYLINE
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline=here_source_polyline)

        result = builder.build(
            scored=scored,
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Byte-identical: same object reference (pass-through, not copy)
        assert result["route"]["polyline"] is scored.candidate.polyline
        # Value equality as well
        assert result["route"]["polyline"] == here_source_polyline

    def test_polyline_with_unicode_and_special_chars(self):
        """Polyline with extended characters is preserved byte-for-byte."""
        exotic_polyline = "BFoz5xJ67i1B1B7PzIhaxL7Y_-~ÄÖÜ"
        builder = ResponseBuilder()
        scored = _make_scored_candidate(polyline=exotic_polyline)

        result = builder.build(
            scored=scored,
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["route"]["polyline"] == exotic_polyline

    @pytest.mark.asyncio
    async def test_polyline_byte_identical_with_rationale(self):
        """Polyline remains byte-identical even when build_with_rationale is used."""
        here_source_polyline = _HERE_POLYLINE
        mock_llm = _make_mock_llm("Route selected for high curvature.")
        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(polyline=here_source_polyline)

        result = await builder.build_with_rationale(
            scored=scored,
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["route"]["polyline"] is scored.candidate.polyline
        assert result["route"]["polyline"] == here_source_polyline


# ---------------------------------------------------------------------------
# Tests: Rationale sentence count (R5.3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOutputContractRationaleSentenceCount:
    """Assert rationale contains between 1 and 3 sentences when non-empty."""

    async def test_rationale_one_sentence(self):
        """Rationale with 1 sentence is valid."""
        mock_llm = _make_mock_llm("This route maximizes curvature for a fun drive.")
        builder = ResponseBuilder(llm=mock_llm)

        result = await builder.build_with_rationale(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert 1 <= len(sentences) <= 3

    async def test_rationale_three_sentences(self):
        """Rationale with exactly 3 sentences is valid."""
        mock_llm = _make_mock_llm(
            "This route scores high on curvature. "
            "The elevation profile adds excitement. "
            "Overall an excellent match for a fun drive."
        )
        builder = ResponseBuilder(llm=mock_llm)

        result = await builder.build_with_rationale(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert len(sentences) == 3

    async def test_rationale_truncated_to_three_sentences(self):
        """LLM returning more than 3 sentences is truncated to exactly 3."""
        mock_llm = _make_mock_llm(
            "First sentence. Second sentence. Third sentence. "
            "Fourth sentence. Fifth sentence."
        )
        builder = ResponseBuilder(llm=mock_llm)

        result = await builder.build_with_rationale(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert len(sentences) == 3

    async def test_rationale_two_sentences(self):
        """Rationale with 2 sentences is valid."""
        mock_llm = _make_mock_llm(
            "Route selected for sustained switchbacks. "
            "The ridge road provides excellent curvature."
        )
        builder = ResponseBuilder(llm=mock_llm)

        result = await builder.build_with_rationale(
            scored=_make_scored_candidate(),
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert 1 <= len(sentences) <= 3
        assert len(sentences) == 2


# ---------------------------------------------------------------------------
# Tests: Degraded axis mention in rationale (R3.3, R3.4)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOutputContractDegradedAxisMention:
    """When degraded is non-empty AND rationale is non-empty, rationale mentions each degraded axis."""

    async def test_single_degraded_axis_mentioned(self):
        """Rationale mentions the single degraded axis 'elevation'."""
        mock_llm = _make_mock_llm(
            "Route selected for high curvature. "
            "Elevation data was unavailable so a neutral value was used."
        )
        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=["elevation"])

        result = await builder.build_with_rationale(
            scored=scored,
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        degraded = result["shaping"]["degraded"]

        assert len(degraded) == 1
        assert "elevation" in degraded
        # Rationale must mention the degraded axis
        assert "elevation" in rationale.lower()

    async def test_multiple_degraded_axes_mentioned(self):
        """Rationale mentions all degraded axes when multiple are degraded."""
        mock_llm = _make_mock_llm(
            "Route selected for curvature. "
            "Elevation data was unavailable. "
            "Nature data was also unavailable."
        )
        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=["elevation", "nature"])

        result = await builder.build_with_rationale(
            scored=scored,
            intent=_make_intent(),
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        degraded = result["shaping"]["degraded"]

        assert len(degraded) == 2
        for axis in degraded:
            assert axis in rationale.lower(), (
                f"Degraded axis '{axis}' not mentioned in rationale: {rationale}"
            )

    async def test_empty_degraded_no_requirement_on_rationale(self):
        """When degraded is empty, rationale has no requirement to mention axes."""
        mock_llm = _make_mock_llm(
            "This route was selected for its excellent curvature and elevation profile."
        )
        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=[])

        result = await builder.build_with_rationale(
            scored=scored,
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # No assertion on rationale content — just verify it's a valid string
        assert isinstance(result["shaping"]["rationale"], str)
        assert result["shaping"]["degraded"] == []

    async def test_degraded_with_sync_build_empty_rationale(self):
        """When using sync build(), rationale is empty so degraded mention check is N/A."""
        builder = ResponseBuilder()
        scored = _make_scored_candidate(degraded=["nature"])

        result = builder.build(
            scored=scored,
            intent=_make_intent(),
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Rationale is empty string with sync build — degraded mention not applicable
        assert result["shaping"]["rationale"] == ""
        assert result["shaping"]["degraded"] == ["nature"]


# ---------------------------------------------------------------------------
# Tests: Full contract integration (exercises all fields together)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestOutputContractFullIntegration:
    """Full integration test exercising the complete output contract with rationale."""

    async def test_complete_contract_with_rationale_and_degraded(self):
        """Full contract with LLM rationale, degraded axes, and all fields validated."""
        mock_llm = _make_mock_llm(
            "Routed via the ridge road for sustained switchbacks. "
            "Nature data was unavailable so a neutral value was applied."
        )
        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=["nature"])
        intent = _make_intent(kind="fun", assumed_default=False)

        result = await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
            via_points=["48.01,8.01"],
        )

        # --- Top-level keys ---
        assert set(result.keys()) == {"route", "shaping", "instructions", "partial_response_blocked"}

        # --- partial_response_blocked ---
        assert result["partial_response_blocked"] is False
        assert isinstance(result["partial_response_blocked"], bool)

        # --- Route ---
        route = result["route"]
        assert route["polyline"] == _HERE_POLYLINE
        assert isinstance(route["polyline"], str)

        # Waypoints
        waypoints = route["waypoints"]
        assert isinstance(waypoints, list)
        assert len(waypoints) == 3  # origin + 1 via + destination
        for wp in waypoints:
            assert "lat" in wp and "lng" in wp and "type" in wp

        # Summary
        assert route["summary"]["distance_m"] == 12500
        assert route["summary"]["duration_s"] == 840

        # --- Shaping ---
        shaping = result["shaping"]
        assert shaping["intent"] == "fun"
        assert isinstance(shaping["assumed_default"], bool)
        assert shaping["assumed_default"] is False

        # Weights sum to 1.0
        weights = shaping["weights"]
        assert abs(sum(weights.values()) - 1.0) < 1e-9

        # Scores have all 5 keys
        scores = shaping["scores"]
        assert set(scores.keys()) == {"curvature", "elevation", "nature", "street_quality", "total"}

        # Iterations
        assert isinstance(shaping["iterations"], int)
        assert shaping["iterations"] >= 0

        # Degraded
        assert isinstance(shaping["degraded"], list)
        assert shaping["degraded"] == ["nature"]

        # Rationale: 1–3 sentences
        rationale = shaping["rationale"]
        assert isinstance(rationale, str)
        sentences = _split_sentences(rationale)
        assert 1 <= len(sentences) <= 3

        # Degraded axis mentioned in rationale
        assert "nature" in rationale.lower()

        # --- Instructions ---
        assert isinstance(result["instructions"], list)
        assert len(result["instructions"]) > 0
        for instr in result["instructions"]:
            assert "action" in instr
            assert "offset_m" in instr

    async def test_complete_contract_blend_default(self):
        """Full contract with blend default (assumed_default=True) and no degraded."""
        mock_llm = _make_mock_llm(
            "No specific qualitative signal was detected so the blend default was applied. "
            "The route balances all four scoring axes equally."
        )
        blend_weights = Weights(curvature=0.25, elevation=0.25, nature=0.25, street_quality=0.25)
        intent = Intent(kind="blend", weights=blend_weights, assumed_default=True)
        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=[])

        result = await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        # Type assertions
        assert isinstance(result["partial_response_blocked"], bool)
        assert result["partial_response_blocked"] is False
        assert isinstance(result["shaping"]["assumed_default"], bool)
        assert result["shaping"]["assumed_default"] is True
        assert isinstance(result["shaping"]["degraded"], list)
        assert result["shaping"]["degraded"] == []

        # Rationale sentence count
        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert 1 <= len(sentences) <= 3
