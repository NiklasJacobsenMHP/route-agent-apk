"""
Unit tests for RoutingBridge.

Verifies:
1. Bridge invokes orchestrator exactly once per call.
2. Slots are correctly mapped to orchestrator parameters.
3. Advisories are captured from the response.
4. Error responses are handled gracefully.
5. SlotState is marked clean after successful routing.

Requirements: R5.1, R5.2, R5.3
Design reference: Correctness Properties / Property 3
"""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass, field

from config import DETOUR_BUDGET, WEIGHT_PRESETS, Weights
from conversation.routing_bridge import BridgeResult, RoutingBridge, _default_geocoder
from conversation.slot_state import Place, SlotState
from models import Advisory, AdvisoryResult, Candidate, RouteSummary, ScoredCandidate


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


def _make_scored_candidate(
    advisory_result: AdvisoryResult | None = None,
) -> ScoredCandidate:
    """Create a minimal ScoredCandidate for testing."""
    candidate = Candidate(
        polyline="test_polyline",
        points=[(48.0, 11.0), (48.1, 11.1)],
        summary=RouteSummary(duration_s=600, length_m=10000),
        spans=[],
        actions=[],
    )
    sc = ScoredCandidate(
        candidate=candidate,
        scores={"curvature": 0.7, "elevation": 0.5, "nature": 0.6, "street_quality": 0.8, "total": 0.65},
        degraded=[],
    )
    if advisory_result is not None:
        sc.advisory_result = advisory_result  # type: ignore[attr-defined]
    return sc


def _make_slot_state(
    destination: Place | None = None,
    origin: Place | None = None,
    intent: str | None = None,
    detour_class: str = "unknown",
) -> SlotState:
    """Create a SlotState with given values."""
    state = SlotState()
    state.destination = destination or Place(name="Munich", lat=48.1351, lng=11.5820)
    state.origin = origin or Place(name="Stuttgart", lat=48.7758, lng=9.1829)
    state.intent = intent
    state.detour_class = detour_class
    state.dirty = True
    return state


@pytest.fixture
def mock_orchestrator():
    """A mock orchestrator with an async run method."""
    orch = AsyncMock()
    orch.run = AsyncMock(return_value=_make_scored_candidate())
    return orch


@pytest.fixture
def mock_geocoder():
    """A mock geocoder that returns lat,lng from Place."""

    async def geocoder(place: Place) -> str:
        if place.lat is not None and place.lng is not None:
            return f"{place.lat},{place.lng}"
        return place.name

    return geocoder


@pytest.fixture
def bridge(mock_orchestrator, mock_geocoder):
    """A RoutingBridge with mocked dependencies."""
    return RoutingBridge(orchestrator=mock_orchestrator, geocoder=mock_geocoder)


# ---------------------------------------------------------------------------
# Test: Orchestrator invoked exactly once per call (R5.1)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_orchestrator_invoked_exactly_once(bridge, mock_orchestrator):
    """Bridge invokes orchestrator exactly once per call."""
    state = _make_slot_state()

    await bridge.invoke(state)

    mock_orchestrator.run.assert_called_once()


@pytest.mark.asyncio
async def test_orchestrator_not_invoked_when_destination_missing(bridge, mock_orchestrator):
    """Bridge does not invoke orchestrator when destination is missing."""
    state = SlotState()  # No destination

    result = await bridge.invoke(state)

    mock_orchestrator.run.assert_not_called()
    assert result.success is False
    assert result.error["error"] == "missing_destination"


@pytest.mark.asyncio
async def test_orchestrator_not_invoked_when_origin_missing(bridge, mock_orchestrator):
    """Bridge does not invoke orchestrator when origin is missing."""
    state = SlotState()
    state.destination = Place(name="Munich", lat=48.1351, lng=11.5820)
    # No origin

    result = await bridge.invoke(state)

    mock_orchestrator.run.assert_not_called()
    assert result.success is False
    assert result.error["error"] == "missing_origin"


# ---------------------------------------------------------------------------
# Test: Slots correctly mapped to orchestrator parameters
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_maps_destination_and_origin_coordinates(bridge, mock_orchestrator):
    """Bridge geocodes destination and origin into lat,lng strings."""
    state = _make_slot_state(
        destination=Place(name="Munich", lat=48.1351, lng=11.5820),
        origin=Place(name="Stuttgart", lat=48.7758, lng=9.1829),
    )

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["dest"] == "48.1351,11.582"
    assert call_kwargs["origin"] == "48.7758,9.1829"


@pytest.mark.asyncio
async def test_maps_no_intent_to_blend_weights_no_intent_kind(bridge, mock_orchestrator):
    """No intent → blend weights, intent_kind=None (normal route)."""
    state = _make_slot_state(intent=None)

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["intent_kind"] is None
    assert call_kwargs["weights"] == WEIGHT_PRESETS["blend"]


@pytest.mark.asyncio
async def test_maps_none_intent_string_to_normal_route(bridge, mock_orchestrator):
    """intent="none" → blend weights, intent_kind=None (normal route)."""
    state = _make_slot_state(intent="none")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["intent_kind"] is None
    assert call_kwargs["weights"] == WEIGHT_PRESETS["blend"]


@pytest.mark.asyncio
async def test_maps_scenic_intent(bridge, mock_orchestrator):
    """intent="scenic" → scenic weights, intent_kind="scenic"."""
    state = _make_slot_state(intent="scenic")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["intent_kind"] == "scenic"
    assert call_kwargs["weights"] == WEIGHT_PRESETS["scenic"]


@pytest.mark.asyncio
async def test_maps_fun_intent(bridge, mock_orchestrator):
    """intent="fun" → fun weights, intent_kind="fun"."""
    state = _make_slot_state(intent="fun")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["intent_kind"] == "fun"
    assert call_kwargs["weights"] == WEIGHT_PRESETS["fun"]


@pytest.mark.asyncio
async def test_maps_blend_intent(bridge, mock_orchestrator):
    """intent="blend" → blend weights, intent_kind="blend"."""
    state = _make_slot_state(intent="blend")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["intent_kind"] == "blend"
    assert call_kwargs["weights"] == WEIGHT_PRESETS["blend"]


@pytest.mark.asyncio
async def test_maps_detour_class_quick(bridge, mock_orchestrator):
    """detour_class="quick" → max_detour=1.10 (+10%)."""
    state = _make_slot_state(detour_class="quick")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["max_detour"] == pytest.approx(1.10)


@pytest.mark.asyncio
async def test_maps_detour_class_some(bridge, mock_orchestrator):
    """detour_class="some" → max_detour=1.25 (+25%)."""
    state = _make_slot_state(detour_class="some")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["max_detour"] == pytest.approx(1.25)


@pytest.mark.asyncio
async def test_maps_detour_class_lots(bridge, mock_orchestrator):
    """detour_class="lots" → max_detour=1.60 (+60%)."""
    state = _make_slot_state(detour_class="lots")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["max_detour"] == pytest.approx(1.60)


@pytest.mark.asyncio
async def test_maps_detour_class_unknown_to_default(bridge, mock_orchestrator):
    """detour_class="unknown" → max_detour=DETOUR_BUDGET (global default)."""
    state = _make_slot_state(detour_class="unknown")

    await bridge.invoke(state)

    call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert call_kwargs["max_detour"] == DETOUR_BUDGET


# ---------------------------------------------------------------------------
# Test: Advisories captured from response (R5.3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_captures_advisories_from_response(mock_geocoder):
    """Advisories attached to the result are captured in BridgeResult."""
    advisories = [
        Advisory(type="weather", severity="caution", message="Rain expected on route"),
        Advisory(type="cold", severity="info", message="Engine still warming up"),
    ]
    advisory_result = AdvisoryResult(
        advisories=advisories,
        weather_checked=True,
        thermal_checked=True,
    )
    scored = _make_scored_candidate(advisory_result=advisory_result)

    mock_orch = AsyncMock()
    mock_orch.run = AsyncMock(return_value=scored)
    bridge = RoutingBridge(orchestrator=mock_orch, geocoder=mock_geocoder)

    state = _make_slot_state(intent="fun")
    result = await bridge.invoke(state)

    assert result.success is True
    assert len(result.advisories) == 2
    assert result.advisories[0].type == "weather"
    assert result.advisories[1].type == "cold"


@pytest.mark.asyncio
async def test_no_advisories_when_not_present(bridge):
    """When no advisory_result is attached, advisories list is empty."""
    state = _make_slot_state()

    result = await bridge.invoke(state)

    assert result.success is True
    assert result.advisories == []


# ---------------------------------------------------------------------------
# Test: Error responses handled gracefully
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_handles_orchestrator_error_response(mock_geocoder):
    """When orchestrator returns an error dict, BridgeResult reflects failure."""
    error_dict = {"error": "route_retrieval_failed", "message": "HERE API timeout"}

    mock_orch = AsyncMock()
    mock_orch.run = AsyncMock(return_value=error_dict)
    bridge = RoutingBridge(orchestrator=mock_orch, geocoder=mock_geocoder)

    state = _make_slot_state()
    result = await bridge.invoke(state)

    assert result.success is False
    assert result.error == error_dict
    assert result.route is None
    assert result.advisories == []


@pytest.mark.asyncio
async def test_state_not_marked_clean_on_error(mock_geocoder):
    """SlotState remains dirty when orchestrator returns an error."""
    error_dict = {"error": "route_retrieval_failed", "message": "timeout"}

    mock_orch = AsyncMock()
    mock_orch.run = AsyncMock(return_value=error_dict)
    bridge = RoutingBridge(orchestrator=mock_orch, geocoder=mock_geocoder)

    state = _make_slot_state()
    assert state.dirty is True

    await bridge.invoke(state)

    assert state.dirty is True


# ---------------------------------------------------------------------------
# Test: SlotState marked clean after successful routing
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_state_marked_clean_on_success(bridge):
    """SlotState.dirty is set to False after successful routing."""
    state = _make_slot_state()
    assert state.dirty is True

    result = await bridge.invoke(state)

    assert result.success is True
    assert state.dirty is False


@pytest.mark.asyncio
async def test_successful_result_contains_scores(bridge):
    """Successful BridgeResult includes the scores dict from ScoredCandidate."""
    state = _make_slot_state()

    result = await bridge.invoke(state)

    assert result.success is True
    assert result.scores is not None
    assert "total" in result.scores
    assert result.scores["total"] == 0.65


# ---------------------------------------------------------------------------
# Test: Default geocoder
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_default_geocoder_uses_lat_lng():
    """Default geocoder returns lat,lng when coordinates are available."""
    place = Place(name="Munich", lat=48.1351, lng=11.5820)
    result = await _default_geocoder(place)
    assert result == "48.1351,11.582"


@pytest.mark.asyncio
async def test_default_geocoder_falls_back_to_name():
    """Default geocoder returns name when no coordinates available."""
    place = Place(name="downtown")
    result = await _default_geocoder(place)
    assert result == "downtown"
