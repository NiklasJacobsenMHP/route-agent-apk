"""
Exhaustive unit tests for DialoguePolicy decision table.

Validates:
- Decision table rows produce correct PolicyAction (R1.1, R1.2, R2.1, R2.2, R2.4)
- At most one question per turn (R2.4)
- Slot change handling — re-route with updated set (R4.4)
- Origin is optional — routing proceeds without it (R4.1)

Requirements: R1.1, R1.2, R1.4, R2.1, R2.2, R2.4, R4.3, R4.4
Design reference: Components and Interfaces / DialoguePolicy
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from conversation.slot_state import Place, SlotState
from conversation.dialogue_policy import DialoguePolicy, PolicyAction, decide


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _state_with(**kwargs) -> SlotState:
    """Create a SlotState with convenient defaults for testing."""
    return SlotState(**kwargs)


def _state_with_destination(**kwargs) -> SlotState:
    """Create a SlotState that already has a destination set."""
    kwargs.setdefault("destination", Place(name="downtown"))
    return SlotState(**kwargs)


# ---------------------------------------------------------------------------
# Test 1: No destination → ASK_DESTINATION
# ---------------------------------------------------------------------------


class TestMissingDestination:
    """Row 1: destination missing → ASK_DESTINATION (R1.2)."""

    def test_no_destination_asks_for_destination(self):
        state = _state_with()
        assert decide(state) == PolicyAction.ASK_DESTINATION

    def test_no_destination_ignores_intent(self):
        """Even with intent set, missing destination takes priority."""
        state = _state_with(intent="scenic")
        assert decide(state) == PolicyAction.ASK_DESTINATION

    def test_no_destination_ignores_detour_class(self):
        state = _state_with(intent="fun", detour_class="some")
        assert decide(state) == PolicyAction.ASK_DESTINATION

    def test_no_destination_with_origin_still_asks(self):
        state = _state_with(origin=Place(name="home"))
        assert decide(state) == PolicyAction.ASK_DESTINATION


# ---------------------------------------------------------------------------
# Test 2: Destination + intent=None → ROUTE_NORMAL
# ---------------------------------------------------------------------------


class TestDestinationNoIntent:
    """Row 2: destination present, no intent → ROUTE_NORMAL (R1.1, R1.4)."""

    def test_destination_intent_none_routes_normal(self):
        state = _state_with_destination(intent=None)
        assert decide(state) == PolicyAction.ROUTE_NORMAL

    def test_destination_intent_literal_none_routes_normal(self):
        """intent='none' (string) also means no shaping desired."""
        state = _state_with_destination(intent="none")
        assert decide(state) == PolicyAction.ROUTE_NORMAL

    def test_destination_no_intent_ignores_detour_class(self):
        """Detour class is irrelevant when no intent is expressed."""
        state = _state_with_destination(intent=None, detour_class="some")
        assert decide(state) == PolicyAction.ROUTE_NORMAL

    def test_destination_no_intent_ignores_detour_asked(self):
        state = _state_with_destination(intent=None, detour_asked=True)
        assert decide(state) == PolicyAction.ROUTE_NORMAL


# ---------------------------------------------------------------------------
# Test 3: Destination + intent="scenic" + detour unknown + not asked → ASK_DETOUR
# ---------------------------------------------------------------------------


class TestScenicDetourUnknownNotAsked:
    """Row 3: intent present, detour unknown, not asked → ASK_DETOUR (R2.1)."""

    def test_scenic_detour_unknown_not_asked(self):
        state = _state_with_destination(
            intent="scenic", detour_class="unknown", detour_asked=False
        )
        assert decide(state) == PolicyAction.ASK_DETOUR


# ---------------------------------------------------------------------------
# Test 4: Destination + intent="fun" + detour unknown + already asked → ROUTE_SHAPED
# ---------------------------------------------------------------------------


class TestFunDetourUnknownAlreadyAsked:
    """Row 4: intent present, detour unknown, already asked → ROUTE_SHAPED (R2.2)."""

    def test_fun_detour_unknown_already_asked(self):
        state = _state_with_destination(
            intent="fun", detour_class="unknown", detour_asked=True
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED


# ---------------------------------------------------------------------------
# Test 5: Destination + intent="scenic" + detour_class="some" → ROUTE_SHAPED
# ---------------------------------------------------------------------------


class TestScenicDetourKnown:
    """Row 5: intent present, detour known → ROUTE_SHAPED."""

    def test_scenic_detour_some(self):
        state = _state_with_destination(
            intent="scenic", detour_class="some"
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED

    def test_scenic_detour_quick(self):
        state = _state_with_destination(
            intent="scenic", detour_class="quick"
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED

    def test_scenic_detour_lots(self):
        state = _state_with_destination(
            intent="scenic", detour_class="lots"
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED


# ---------------------------------------------------------------------------
# Test 6: Destination + intent="blend" + detour unknown + not asked → ASK_DETOUR
# ---------------------------------------------------------------------------


class TestBlendDetourUnknownNotAsked:
    """Row 3 with blend intent → ASK_DETOUR."""

    def test_blend_detour_unknown_not_asked(self):
        state = _state_with_destination(
            intent="blend", detour_class="unknown", detour_asked=False
        )
        assert decide(state) == PolicyAction.ASK_DETOUR


# ---------------------------------------------------------------------------
# Test 7: Destination + intent="blend" + detour_class="lots" → ROUTE_SHAPED
# ---------------------------------------------------------------------------


class TestBlendDetourKnown:
    """Row 5 with blend intent and known detour → ROUTE_SHAPED."""

    def test_blend_detour_lots(self):
        state = _state_with_destination(
            intent="blend", detour_class="lots"
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED

    def test_blend_detour_quick(self):
        state = _state_with_destination(
            intent="blend", detour_class="quick"
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED


# ---------------------------------------------------------------------------
# Test 8: At most one question per turn (R2.4)
# ---------------------------------------------------------------------------


class TestOneQuestionPerTurn:
    """The policy returns exactly one action — never a double-ask (R2.4)."""

    def test_decide_returns_single_action(self):
        """decide() always returns a single PolicyAction, not a list."""
        state = _state_with()
        action = decide(state)
        assert isinstance(action, PolicyAction)

    def test_ask_destination_is_the_only_question_when_destination_missing(self):
        """Even if detour is also unknown, only destination is asked."""
        state = _state_with(intent="scenic", detour_class="unknown", detour_asked=False)
        action = decide(state)
        # Destination missing takes priority — only one question
        assert action == PolicyAction.ASK_DESTINATION

    def test_ask_detour_does_not_also_ask_destination(self):
        """When detour question fires, destination must already be present."""
        state = _state_with_destination(
            intent="fun", detour_class="unknown", detour_asked=False
        )
        action = decide(state)
        assert action == PolicyAction.ASK_DETOUR
        assert action != PolicyAction.ASK_DESTINATION

    def test_no_question_actions_are_route_actions(self):
        """ROUTE_NORMAL and ROUTE_SHAPED are not questions."""
        ask_actions = {PolicyAction.ASK_DESTINATION, PolicyAction.ASK_DETOUR}
        route_actions = {PolicyAction.ROUTE_NORMAL, PolicyAction.ROUTE_SHAPED}
        assert ask_actions.isdisjoint(route_actions)


# ---------------------------------------------------------------------------
# Test 9: Slot change (dirty=True after previous route) → re-route (R4.4)
# ---------------------------------------------------------------------------


class TestSlotChangeReroute:
    """Slot changes trigger re-routing with updated set (R4.4)."""

    def test_dirty_after_destination_change_still_routes(self):
        """After a slot change, the policy still returns a route action."""
        state = _state_with_destination(intent=None)
        state.mark_clean()  # Simulate previous route completed

        # Driver changes destination
        state.update_slot("destination", Place(name="the beach"))
        assert state.dirty is True

        # Policy still returns route action (caller checks dirty to re-invoke)
        action = decide(state)
        assert action == PolicyAction.ROUTE_NORMAL

    def test_dirty_after_intent_change_routes_shaped(self):
        """Changing intent from None to scenic triggers shaped route."""
        state = _state_with_destination(intent=None)
        state.mark_clean()

        state.update_slot("intent", "scenic")
        state.update_slot("detour_class", "some")
        assert state.dirty is True

        action = decide(state)
        assert action == PolicyAction.ROUTE_SHAPED

    def test_dirty_preserves_other_slots(self):
        """Changing one slot preserves the others."""
        state = _state_with_destination(
            origin=Place(name="home"),
            intent="scenic",
            detour_class="quick",
        )
        state.mark_clean()

        # Change destination only
        state.update_slot("destination", Place(name="the mountains"))
        assert state.dirty is True
        assert state.origin.name == "home"
        assert state.intent == "scenic"
        assert state.detour_class == "quick"

        action = decide(state)
        assert action == PolicyAction.ROUTE_SHAPED


# ---------------------------------------------------------------------------
# Test 10: Origin is optional — routing proceeds without it (R4.1)
# ---------------------------------------------------------------------------


class TestOriginOptional:
    """Destination is the only required slot; origin is optional (R4.1)."""

    def test_destination_present_no_origin_routes_normal(self):
        state = _state_with_destination(origin=None, intent=None)
        assert decide(state) == PolicyAction.ROUTE_NORMAL

    def test_destination_present_no_origin_routes_shaped(self):
        state = _state_with_destination(
            origin=None, intent="scenic", detour_class="some"
        )
        assert decide(state) == PolicyAction.ROUTE_SHAPED

    def test_destination_present_with_origin_routes_same(self):
        """Having an origin doesn't change the policy decision."""
        state_no_origin = _state_with_destination(origin=None, intent="fun", detour_class="lots")
        state_with_origin = _state_with_destination(
            origin=Place(name="home"), intent="fun", detour_class="lots"
        )
        assert decide(state_no_origin) == decide(state_with_origin) == PolicyAction.ROUTE_SHAPED


# ---------------------------------------------------------------------------
# DialoguePolicy class interface
# ---------------------------------------------------------------------------


class TestDialoguePolicyClass:
    """The DialoguePolicy class wraps the decide function."""

    def test_class_decide_matches_function(self):
        policy = DialoguePolicy()
        state = _state_with_destination(intent="scenic", detour_class="unknown", detour_asked=False)
        assert policy.decide(state) == decide(state) == PolicyAction.ASK_DETOUR

    def test_class_is_stateless(self):
        """Policy holds no state — same input always gives same output."""
        policy = DialoguePolicy()
        state = _state_with_destination(intent=None)
        assert policy.decide(state) == PolicyAction.ROUTE_NORMAL
        assert policy.decide(state) == PolicyAction.ROUTE_NORMAL
