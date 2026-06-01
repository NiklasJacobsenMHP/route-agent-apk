"""
Integration tests for the conversational routing layer.

Exercises the FULL multi-turn conversation flow by wiring together all
components (with mocked LLM and orchestrator) to verify end-to-end behavior.

Scenarios:
1. Single invocation after slots resolve (R5.1, R5.2)
2. Destination-only message yields normal route with no extra questions (R1.1, R1.4)
3. Changing destination mid-session re-routes preserving other slots (R4.4)
4. Advisories surface in plain language (R5.3)
5. Zero invocations while questions outstanding (R5.2)

Requirements: R1.1, R1.4, R4.4, R5.1, R5.2, R5.3
Design reference: Correctness Properties / Properties 1, 3, 6
"""

from __future__ import annotations

import json
import pytest
from unittest.mock import AsyncMock

from conversation.slot_state import Place, SlotState
from conversation.session_store import SessionStore
from conversation.nlu_extractor import NLUExtractor, NLUResult
from conversation.dialogue_policy import DialoguePolicy, PolicyAction
from conversation.routing_bridge import RoutingBridge, BridgeResult
from conversation.response_phraser import ResponsePhraser, lint_banned_terms
from models import Advisory, AdvisoryResult, Candidate, RouteSummary, ScoredCandidate


# ---------------------------------------------------------------------------
# Helpers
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
        scores={
            "curvature": 0.7,
            "elevation": 0.5,
            "nature": 0.6,
            "street_quality": 0.8,
            "total": 0.65,
        },
        degraded=[],
    )
    if advisory_result is not None:
        sc.advisory_result = advisory_result  # type: ignore[attr-defined]
    return sc


def _make_nlu_llm(responses: list[dict]) -> callable:
    """
    Create a mock LLM for NLUExtractor that returns pre-defined JSON responses.

    Each call pops the next response from the list.
    """
    call_index = [0]

    def llm_invoke(system_prompt: str, user_message: str) -> str:
        idx = call_index[0]
        call_index[0] += 1
        if idx < len(responses):
            return json.dumps(responses[idx])
        # Default: return empty extraction
        return json.dumps({"destination": None, "intent": None, "detour_class": "unknown"})

    return llm_invoke


def _make_phraser_llm() -> callable:
    """
    Create a mock LLM for ResponsePhraser that returns clean driver-facing text.

    Returns experiential language without any banned terms.
    """

    def llm_invoke(system_prompt: str, user_message: str) -> str:
        # Return a clean, driver-facing response
        if "advisory" in user_message.lower() or "Advisories to relay" in user_message:
            return (
                "I found a nice route for you, about 10 minutes. "
                "Heads up: rain is expected along part of the route."
            )
        return "I found a great route through the hills, about ten minutes."

    return llm_invoke


async def _mock_geocoder(place: Place) -> str:
    """Mock geocoder that returns lat,lng or name."""
    if place.lat is not None and place.lng is not None:
        return f"{place.lat},{place.lng}"
    return place.name


def _run_turn(
    nlu: NLUExtractor,
    policy: DialoguePolicy,
    state: SlotState,
    message: str,
) -> PolicyAction:
    """
    Simulate a single conversation turn (NLU extraction + policy decision).

    Updates the SlotState with extracted slots and returns the policy action.
    Does NOT invoke routing — that's the caller's responsibility based on action.
    """
    # Step 1: Extract slots from message
    result = nlu.extract(message)

    # Step 2: Update SlotState with extracted slots
    if result.destination is not None:
        state.update_slot("destination", Place(name=result.destination))
    if result.intent is not None:
        state.update_slot("intent", result.intent)
    if result.detour_class != "unknown":
        state.update_slot("detour_class", result.detour_class)

    # Step 3: Get policy decision
    action = policy.decide(state)
    return action


# ---------------------------------------------------------------------------
# Test 1: Single invocation after slots resolve (R5.1, R5.2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_invocation_after_slots_resolve():
    """
    Multi-turn session: first message has no destination → ASK_DESTINATION.
    Second message provides destination → ROUTE_NORMAL.
    Orchestrator called exactly ONCE (after slots resolved), ZERO times while
    question was outstanding.

    Validates: Requirements R5.1, R5.2
    """
    # Setup
    store = SessionStore()
    state = store.get_or_create("session-1")
    # Provide origin so routing can proceed
    state.origin = Place(name="home", lat=48.0, lng=11.0)

    nlu_responses = [
        # Turn 1: no destination, just a greeting
        {"destination": None, "intent": None, "detour_class": "unknown"},
        # Turn 2: destination provided
        {"destination": "downtown", "intent": None, "detour_class": "unknown"},
    ]
    nlu = NLUExtractor(llm_invoke=_make_nlu_llm(nlu_responses))
    policy = DialoguePolicy()

    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value=_make_scored_candidate())
    bridge = RoutingBridge(orchestrator=mock_orchestrator, geocoder=_mock_geocoder)

    # Turn 1: no destination → ASK_DESTINATION
    action1 = _run_turn(nlu, policy, state, "I want to go somewhere")
    assert action1 == PolicyAction.ASK_DESTINATION

    # Assert: orchestrator NOT called while question is outstanding
    mock_orchestrator.run.assert_not_called()

    # Turn 2: destination provided → ROUTE_NORMAL
    action2 = _run_turn(nlu, policy, state, "take me downtown")
    assert action2 == PolicyAction.ROUTE_NORMAL

    # Now invoke routing (as the conversation manager would)
    result = await bridge.invoke(state)
    assert result.success is True

    # Assert: orchestrator called exactly ONCE
    mock_orchestrator.run.assert_called_once()


# ---------------------------------------------------------------------------
# Test 2: Destination-only message yields normal route, no extra questions (R1.1, R1.4)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_destination_only_yields_normal_route_no_questions():
    """
    Single message: "take me downtown" → destination extracted, no intent.
    DialoguePolicy returns ROUTE_NORMAL immediately. No clarifying questions asked.
    Route produced in one turn.

    Validates: Requirements R1.1, R1.4
    """
    # Setup
    store = SessionStore()
    state = store.get_or_create("session-2")
    state.origin = Place(name="home", lat=48.0, lng=11.0)

    nlu_responses = [
        # Single message: destination only, no intent
        {"destination": "downtown", "intent": None, "detour_class": "unknown"},
    ]
    nlu = NLUExtractor(llm_invoke=_make_nlu_llm(nlu_responses))
    policy = DialoguePolicy()

    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value=_make_scored_candidate())
    bridge = RoutingBridge(orchestrator=mock_orchestrator, geocoder=_mock_geocoder)
    phraser = ResponsePhraser(llm_invoke=_make_phraser_llm())

    # Single turn: destination provided → ROUTE_NORMAL immediately
    action = _run_turn(nlu, policy, state, "take me downtown")
    assert action == PolicyAction.ROUTE_NORMAL

    # No ASK_* actions were returned — no questions asked
    # Invoke routing
    result = await bridge.invoke(state)
    assert result.success is True

    # Produce driver-facing response
    response = phraser.phrase_route(result)
    assert len(response) > 0

    # Verify no banned terms in the response
    violations = lint_banned_terms(response)
    assert violations == []

    # Orchestrator called exactly once
    mock_orchestrator.run.assert_called_once()


# ---------------------------------------------------------------------------
# Test 3: Changing destination mid-session re-routes preserving other slots (R4.4)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_changing_destination_preserves_other_slots():
    """
    Turn 1: "scenic route to the coast" → destination + intent extracted.
    Turn 2: detour question answered → ROUTE_SHAPED, orchestrator called.
    Turn 3: "actually, take me to the mountains instead" → destination changes.
    Assert: intent and detour_class preserved, new destination used.
    Assert: orchestrator called again (re-route) with updated destination but same intent/detour.

    Validates: Requirement R4.4
    """
    # Setup
    store = SessionStore()
    state = store.get_or_create("session-3")
    state.origin = Place(name="home", lat=48.0, lng=11.0)

    nlu_responses = [
        # Turn 1: destination + scenic intent
        {"destination": "the coast", "intent": "scenic", "detour_class": "unknown"},
        # Turn 2: detour answer
        {"destination": None, "intent": None, "detour_class": "some"},
        # Turn 3: new destination
        {"destination": "the mountains", "intent": None, "detour_class": "unknown"},
    ]
    nlu = NLUExtractor(llm_invoke=_make_nlu_llm(nlu_responses))
    policy = DialoguePolicy()

    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value=_make_scored_candidate())
    bridge = RoutingBridge(orchestrator=mock_orchestrator, geocoder=_mock_geocoder)

    # Turn 1: destination + intent → ASK_DETOUR (intent present, detour unknown)
    action1 = _run_turn(nlu, policy, state, "scenic route to the coast")
    assert action1 == PolicyAction.ASK_DETOUR
    # Mark that detour was asked
    state.detour_asked = True

    # Turn 2: detour answered → ROUTE_SHAPED
    action2 = _run_turn(nlu, policy, state, "a little longer is fine")
    assert action2 == PolicyAction.ROUTE_SHAPED

    # Invoke routing (first route)
    result1 = await bridge.invoke(state)
    assert result1.success is True
    assert mock_orchestrator.run.call_count == 1

    # Capture first call args
    first_call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert first_call_kwargs["dest"] == "the coast"

    # Turn 3: change destination → state becomes dirty, re-route needed
    action3 = _run_turn(nlu, policy, state, "actually, take me to the mountains instead")

    # The intent and detour_class should be preserved
    assert state.intent == "scenic"
    assert state.detour_class == "some"
    assert state.destination.name == "the mountains"
    assert state.dirty is True

    # Policy should still say ROUTE_SHAPED (all slots filled)
    assert action3 == PolicyAction.ROUTE_SHAPED

    # Invoke routing again (re-route with new destination)
    result2 = await bridge.invoke(state)
    assert result2.success is True
    assert mock_orchestrator.run.call_count == 2

    # Verify second call uses new destination but same intent/detour
    second_call_kwargs = mock_orchestrator.run.call_args.kwargs
    assert second_call_kwargs["dest"] == "the mountains"
    assert second_call_kwargs["intent_kind"] == "scenic"
    assert second_call_kwargs["max_detour"] == pytest.approx(1.25)  # "some" → +25%


# ---------------------------------------------------------------------------
# Test 4: Advisories surface in plain language (R5.3)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_advisories_surface_in_plain_language():
    """
    Route with advisories in the response.
    Assert ResponsePhraser output includes advisory text.
    Assert advisory text passes banned-term lint.
    Assert advisory text is in plain language (no internal terms).

    Validates: Requirement R5.3
    """
    # Setup with advisories
    advisories = [
        Advisory(
            type="weather",
            severity="caution",
            message="Rain expected along part of the route",
        ),
        Advisory(
            type="cold",
            severity="info",
            message="Temperatures are low, roads may be slippery",
        ),
    ]
    advisory_result = AdvisoryResult(
        advisories=advisories,
        weather_checked=True,
        thermal_checked=True,
    )
    scored = _make_scored_candidate(advisory_result=advisory_result)

    store = SessionStore()
    state = store.get_or_create("session-4")
    state.origin = Place(name="home", lat=48.0, lng=11.0)

    nlu_responses = [
        {"destination": "the coast", "intent": "fun", "detour_class": "some"},
    ]
    nlu = NLUExtractor(llm_invoke=_make_nlu_llm(nlu_responses))
    policy = DialoguePolicy()

    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value=scored)
    bridge = RoutingBridge(orchestrator=mock_orchestrator, geocoder=_mock_geocoder)
    phraser = ResponsePhraser(llm_invoke=_make_phraser_llm())

    # Single turn: all slots filled → ROUTE_SHAPED
    action = _run_turn(nlu, policy, state, "fun drive to the coast, some extra time is fine")
    assert action == PolicyAction.ROUTE_SHAPED

    # Invoke routing
    result = await bridge.invoke(state)
    assert result.success is True
    assert len(result.advisories) == 2

    # Produce driver-facing response
    response = phraser.phrase_route(result)

    # Assert advisory text is present in the response
    assert "rain" in response.lower()

    # Assert response passes banned-term lint (no internal terms)
    violations = lint_banned_terms(response)
    assert violations == [], f"Banned terms found in response: {violations}"

    # Assert individual advisory phrasing is clean
    for adv in result.advisories:
        phrased = phraser.phrase_advisory(adv)
        adv_violations = lint_banned_terms(phrased)
        assert adv_violations == [], f"Banned terms in advisory: {adv_violations}"
        # Verify plain language (no internal jargon)
        assert "score" not in phrased.lower()
        assert "threshold" not in phrased.lower()
        assert "polyline" not in phrased.lower()


# ---------------------------------------------------------------------------
# Test 5: Zero invocations while questions outstanding (R5.2)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_zero_invocations_while_questions_outstanding():
    """
    Message with intent but no destination → ASK_DESTINATION.
    Assert orchestrator NOT called.
    Message with destination + intent + detour unknown → ASK_DETOUR.
    Assert orchestrator still NOT called.
    Answer detour question → ROUTE_SHAPED.
    Assert orchestrator called exactly once total.

    Validates: Requirement R5.2
    """
    # Setup
    store = SessionStore()
    state = store.get_or_create("session-5")
    state.origin = Place(name="home", lat=48.0, lng=11.0)

    nlu_responses = [
        # Turn 1: intent but no destination
        {"destination": None, "intent": "scenic", "detour_class": "unknown"},
        # Turn 2: destination provided (intent already in state)
        {"destination": "the coast", "intent": None, "detour_class": "unknown"},
        # Turn 3: detour answer
        {"destination": None, "intent": None, "detour_class": "lots"},
    ]
    nlu = NLUExtractor(llm_invoke=_make_nlu_llm(nlu_responses))
    policy = DialoguePolicy()

    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value=_make_scored_candidate())
    bridge = RoutingBridge(orchestrator=mock_orchestrator, geocoder=_mock_geocoder)

    # Turn 1: intent but no destination → ASK_DESTINATION
    action1 = _run_turn(nlu, policy, state, "I want a scenic drive")
    assert action1 == PolicyAction.ASK_DESTINATION
    # Orchestrator NOT called
    mock_orchestrator.run.assert_not_called()

    # Turn 2: destination provided, intent already in state, detour unknown → ASK_DETOUR
    action2 = _run_turn(nlu, policy, state, "to the coast")
    assert action2 == PolicyAction.ASK_DETOUR
    # Mark detour as asked
    state.detour_asked = True
    # Orchestrator still NOT called
    mock_orchestrator.run.assert_not_called()

    # Turn 3: detour answered → ROUTE_SHAPED
    action3 = _run_turn(nlu, policy, state, "I've got all afternoon")
    assert action3 == PolicyAction.ROUTE_SHAPED

    # Now invoke routing
    result = await bridge.invoke(state)
    assert result.success is True

    # Orchestrator called exactly ONCE total
    mock_orchestrator.run.assert_called_once()
