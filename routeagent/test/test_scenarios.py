"""
End-to-end scenario tests for the Route Shaping Agent.

Each scenario exercises the full pipeline locally with mocked HERE API and
mocked LLM responses:
  IntentParser → sporty adjustment → Orchestrator.generation_pass → ResponseBuilder

Scenarios:
1. "scenic" intent
2. "fun" intent
3. Blended/ambiguous (blend default applied)
4. Empty intent (rejected before generation)
5. Sporty vehicle + fun intent (weights adjusted to 0.55/0.45/0.00/0.00)

Requirements: R1, R3, R5, R7
"""

from __future__ import annotations

import sys
import os
from unittest.mock import AsyncMock, patch

import pytest

# Ensure src is on the path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Weights, WEIGHT_PRESETS, SPORTY_FUN_WEIGHTS
from models import (
    Action,
    Candidate,
    EmptyIntentError,
    Intent,
    RouteSummary,
    ScoredCandidate,
    Span,
)
from intent_parser import IntentParser
from vehicle import VehicleProfile, apply_sporty_adjustment
from orchestrator import Orchestrator
from scorer import RouteScorer
from here_client import HereClient
from response_builder import ResponseBuilder


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_candidate(polyline: str = "BFoz5xJ67i1B1B7PB7PB", length_m: int = 12000) -> Candidate:
    """Create a minimal Candidate as returned by HereClient."""
    return Candidate(
        polyline=polyline,
        points=[],
        summary=RouteSummary(duration_s=720, length_m=length_m),
        spans=[
            Span(offset=0, length=length_m, names=[{"value": "B500"}], street_attributes=[]),
        ],
        actions=[
            Action(action="depart", duration=0, length=0, instruction="Head north on B500"),
            Action(action="turn", duration=30, length=500, instruction="Turn left onto Bergstraße"),
            Action(action="arrive", duration=0, length=0, instruction="Arrive at destination"),
        ],
    )


def _make_decoded_candidate(
    polyline: str = "BFoz5xJ67i1B1B7PB7PB",
    length_m: int = 12000,
) -> Candidate:
    """Create a Candidate with decoded points (simulating a curvy route)."""
    # Points that form a zigzag pattern for non-trivial curvature scoring
    points = [
        (48.000, 8.000),
        (48.005, 8.010),
        (48.010, 8.000),
        (48.015, 8.010),
        (48.020, 8.000),
        (48.025, 8.010),
    ]
    return Candidate(
        polyline=polyline,
        points=points,
        summary=RouteSummary(duration_s=720, length_m=length_m),
        spans=[
            Span(offset=0, length=length_m, names=[{"value": "B500"}], street_attributes=[]),
        ],
        actions=[
            Action(action="depart", duration=0, length=0, instruction="Head north on B500"),
            Action(action="turn", duration=30, length=500, instruction="Turn left onto Bergstraße"),
            Action(action="arrive", duration=0, length=0, instruction="Arrive at destination"),
        ],
    )


def _mock_llm_scenic() -> dict:
    """LLM response for scenic intent."""
    return {
        "kind": "scenic",
        "weights": {
            "curvature": 0.10,
            "elevation": 0.10,
            "nature": 0.50,
            "street_quality": 0.30,
        },
        "assumed_default": False,
    }


def _mock_llm_fun() -> dict:
    """LLM response for fun intent."""
    return {
        "kind": "fun",
        "weights": {
            "curvature": 0.40,
            "elevation": 0.30,
            "nature": 0.15,
            "street_quality": 0.15,
        },
        "assumed_default": False,
    }


def _mock_llm_blend_default() -> dict:
    """LLM response for ambiguous/blend intent with assumed_default=True."""
    return {
        "kind": "blend",
        "weights": {
            "curvature": 0.25,
            "elevation": 0.25,
            "nature": 0.25,
            "street_quality": 0.25,
        },
        "assumed_default": True,
    }


def _validate_output_contract(response: dict) -> None:
    """Assert all required fields are present in the output contract."""
    # Top-level fields
    assert "route" in response
    assert "shaping" in response
    assert "instructions" in response
    assert "partial_response_blocked" in response
    assert response["partial_response_blocked"] is False

    # Route fields
    route = response["route"]
    assert "polyline" in route
    assert "waypoints" in route
    assert "summary" in route
    assert "distance_m" in route["summary"]
    assert "duration_s" in route["summary"]

    # Shaping fields
    shaping = response["shaping"]
    assert "intent" in shaping
    assert "assumed_default" in shaping
    assert "weights" in shaping
    assert "scores" in shaping
    assert "iterations" in shaping
    assert "degraded" in shaping
    assert "rationale" in shaping

    # Weights sub-fields
    weights = shaping["weights"]
    assert "curvature" in weights
    assert "elevation" in weights
    assert "nature" in weights
    assert "street_quality" in weights

    # Scores sub-fields
    scores = shaping["scores"]
    assert "curvature" in scores
    assert "elevation" in scores
    assert "nature" in scores
    assert "street_quality" in scores
    assert "total" in scores

    # All scores in [0, 1]
    for axis in ("curvature", "elevation", "nature", "street_quality", "total"):
        assert 0.0 <= scores[axis] <= 1.0, f"Score '{axis}' out of range: {scores[axis]}"

    # Weight sum == 1.0
    w_sum = weights["curvature"] + weights["elevation"] + weights["nature"] + weights["street_quality"]
    assert abs(w_sum - 1.0) < 1e-9, f"Weights must sum to 1.0, got {w_sum}"


# ---------------------------------------------------------------------------
# Scenario 1: "scenic" intent
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scenario_scenic_intent():
    """
    User says "I want a scenic drive through nature".
    Mock LLM returns kind="scenic", weights matching scenic preset.
    Mock HERE returns candidates.
    Assert: valid output contract, intent="scenic", nature/street_quality weights are high.
    """
    # --- Arrange: mock LLM ---
    mock_llm = AsyncMock(return_value=_mock_llm_scenic())

    # --- Arrange: mock HERE client ---
    raw_candidates = [_make_candidate(), _make_candidate("BFoz5xJ67i1B1B7PB7PBalt")]
    decoded = _make_decoded_candidate()

    mock_here_client = AsyncMock(spec=HereClient)
    mock_here_client.route = AsyncMock(return_value=raw_candidates)

    # --- Act: run the full pipeline ---
    # 1. Parse intent
    parser = IntentParser(llm=mock_llm)
    intent = await parser.parse("I want a scenic drive through nature")

    # 2. No sporty adjustment (no vehicle profile)
    intent = apply_sporty_adjustment(intent, vehicle=None)

    # 3. Generation pass
    scorer = RouteScorer()
    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_here_client, scorer=scorer)
        best = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.5,8.5",
            weights=intent.weights,
        )

    assert isinstance(best, ScoredCandidate)

    # 4. Build response
    builder = ResponseBuilder()
    response = builder.build(
        scored=best,
        intent=intent,
        iterations=0,
        origin="48.0,8.0",
        dest="48.5,8.5",
    )

    # --- Assert ---
    _validate_output_contract(response)
    assert response["shaping"]["intent"] == "scenic"
    assert response["shaping"]["assumed_default"] is False

    # Nature and street_quality weights should be high for scenic
    weights = response["shaping"]["weights"]
    assert weights["nature"] >= 0.40
    assert weights["street_quality"] >= 0.25
    # Curvature and elevation should be low for scenic
    assert weights["curvature"] <= 0.15
    assert weights["elevation"] <= 0.15


# ---------------------------------------------------------------------------
# Scenario 2: "fun" intent
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scenario_fun_intent():
    """
    User says "Give me a fun twisty road".
    Mock LLM returns kind="fun", weights matching fun preset.
    Mock HERE returns candidates.
    Assert: valid output contract, intent="fun", curvature/elevation weights are high.
    """
    # --- Arrange: mock LLM ---
    mock_llm = AsyncMock(return_value=_mock_llm_fun())

    # --- Arrange: mock HERE client ---
    raw_candidates = [_make_candidate()]
    decoded = _make_decoded_candidate()

    mock_here_client = AsyncMock(spec=HereClient)
    mock_here_client.route = AsyncMock(return_value=raw_candidates)

    # --- Act ---
    parser = IntentParser(llm=mock_llm)
    intent = await parser.parse("Give me a fun twisty road")

    intent = apply_sporty_adjustment(intent, vehicle=None)

    scorer = RouteScorer()
    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_here_client, scorer=scorer)
        best = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.5,8.5",
            weights=intent.weights,
        )

    assert isinstance(best, ScoredCandidate)

    builder = ResponseBuilder()
    response = builder.build(
        scored=best,
        intent=intent,
        iterations=0,
        origin="48.0,8.0",
        dest="48.5,8.5",
    )

    # --- Assert ---
    _validate_output_contract(response)
    assert response["shaping"]["intent"] == "fun"
    assert response["shaping"]["assumed_default"] is False

    # Curvature and elevation weights should be high for fun
    weights = response["shaping"]["weights"]
    assert weights["curvature"] >= 0.35
    assert weights["elevation"] >= 0.25
    # Nature and street_quality should be low for fun
    assert weights["nature"] <= 0.20
    assert weights["street_quality"] <= 0.20


# ---------------------------------------------------------------------------
# Scenario 3: Blended/ambiguous (blend default applied)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scenario_blended_ambiguous():
    """
    User says "Take me somewhere nice" (ambiguous, no scenic/fun vocabulary).
    Mock LLM returns kind="blend", assumed_default=true.
    Assert: valid output contract, intent="blend", assumed_default=true,
            weights are all 0.25, rationale mentions blend default.
    """
    # --- Arrange: mock LLM ---
    mock_llm = AsyncMock(return_value=_mock_llm_blend_default())

    # --- Arrange: mock HERE client ---
    raw_candidates = [_make_candidate()]
    decoded = _make_decoded_candidate()

    mock_here_client = AsyncMock(spec=HereClient)
    mock_here_client.route = AsyncMock(return_value=raw_candidates)

    # --- Arrange: mock rationale LLM ---
    mock_rationale_llm = AsyncMock(
        return_value="No specific scenic or fun vocabulary was detected, so the blend default was applied. The route balances all criteria equally."
    )

    # --- Act ---
    parser = IntentParser(llm=mock_llm)
    intent = await parser.parse("Take me somewhere nice")

    intent = apply_sporty_adjustment(intent, vehicle=None)

    scorer = RouteScorer()
    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_here_client, scorer=scorer)
        best = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.5,8.5",
            weights=intent.weights,
        )

    assert isinstance(best, ScoredCandidate)

    builder = ResponseBuilder(llm=mock_rationale_llm)
    response = await builder.build_with_rationale(
        scored=best,
        intent=intent,
        iterations=0,
        origin="48.0,8.0",
        dest="48.5,8.5",
    )

    # --- Assert ---
    _validate_output_contract(response)
    assert response["shaping"]["intent"] == "blend"
    assert response["shaping"]["assumed_default"] is True

    # All weights should be 0.25 for blend
    weights = response["shaping"]["weights"]
    assert weights["curvature"] == 0.25
    assert weights["elevation"] == 0.25
    assert weights["nature"] == 0.25
    assert weights["street_quality"] == 0.25

    # Rationale should mention blend default
    rationale = response["shaping"]["rationale"]
    assert "blend" in rationale.lower() or "default" in rationale.lower()


# ---------------------------------------------------------------------------
# Scenario 4: Empty intent (rejected before generation)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scenario_empty_intent_rejected():
    """
    User sends "" (empty string).
    Assert: EmptyIntentError raised before any generation, no HERE calls made.
    """
    # --- Arrange ---
    mock_llm = AsyncMock()  # Should never be called
    mock_here_client = AsyncMock(spec=HereClient)
    mock_here_client.route = AsyncMock()  # Should never be called

    # --- Act & Assert ---
    parser = IntentParser(llm=mock_llm)

    with pytest.raises(EmptyIntentError):
        await parser.parse("")

    # LLM should NOT have been called
    mock_llm.assert_not_called()

    # HERE client should NOT have been called
    mock_here_client.route.assert_not_called()


# ---------------------------------------------------------------------------
# Scenario 5: Sporty vehicle + fun intent
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_scenario_sporty_vehicle_fun_intent():
    """
    User says "Give me curves" with vehicle.type="sporty".
    Mock LLM returns kind="fun".
    Assert: weights adjusted to (0.55, 0.45, 0.00, 0.00), valid output contract.
    """
    # --- Arrange: mock LLM ---
    mock_llm = AsyncMock(return_value=_mock_llm_fun())

    # --- Arrange: mock HERE client ---
    raw_candidates = [_make_candidate()]
    decoded = _make_decoded_candidate()

    mock_here_client = AsyncMock(spec=HereClient)
    mock_here_client.route = AsyncMock(return_value=raw_candidates)

    # --- Act ---
    parser = IntentParser(llm=mock_llm)
    intent = await parser.parse("Give me curves")

    # Apply sporty adjustment
    vehicle = VehicleProfile(type="sporty")
    intent = apply_sporty_adjustment(intent, vehicle)

    # Verify weights were adjusted correctly
    assert intent.weights.curvature == 0.55
    assert intent.weights.elevation == 0.45
    assert intent.weights.nature == 0.00
    assert intent.weights.street_quality == 0.00

    scorer = RouteScorer()
    with patch("orchestrator.decode_into_candidate", return_value=decoded):
        orchestrator = Orchestrator(here_client=mock_here_client, scorer=scorer)
        best = await orchestrator.generation_pass(
            origin="48.0,8.0",
            dest="48.5,8.5",
            weights=intent.weights,
        )

    assert isinstance(best, ScoredCandidate)

    builder = ResponseBuilder()
    response = builder.build(
        scored=best,
        intent=intent,
        iterations=0,
        origin="48.0,8.0",
        dest="48.5,8.5",
    )

    # --- Assert ---
    _validate_output_contract(response)
    assert response["shaping"]["intent"] == "fun"

    # Weights must be the sporty+fun adjusted values
    weights = response["shaping"]["weights"]
    assert weights["curvature"] == 0.55
    assert weights["elevation"] == 0.45
    assert weights["nature"] == 0.00
    assert weights["street_quality"] == 0.00
