"""
Unit tests for SlotState and SessionStore.

Validates:
- SlotState dataclass defaults and field types (R4.1)
- Session-scoped persistence across turns (R4.2)
- Discarding state on session end/reset (R6.1, R6.2)
- No persistence beyond the session
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from conversation.slot_state import Place, SlotState
from conversation.session_store import SessionStore


# ---------------------------------------------------------------------------
# SlotState defaults
# ---------------------------------------------------------------------------


class TestSlotStateDefaults:
    """SlotState initializes with correct defaults (R4.1)."""

    def test_destination_defaults_to_none(self):
        state = SlotState()
        assert state.destination is None

    def test_origin_defaults_to_none(self):
        state = SlotState()
        assert state.origin is None

    def test_intent_defaults_to_none(self):
        state = SlotState()
        assert state.intent is None

    def test_detour_class_defaults_to_unknown(self):
        state = SlotState()
        assert state.detour_class == "unknown"

    def test_detour_asked_defaults_to_false(self):
        state = SlotState()
        assert state.detour_asked is False

    def test_dirty_defaults_to_true(self):
        state = SlotState()
        assert state.dirty is True


# ---------------------------------------------------------------------------
# Place dataclass
# ---------------------------------------------------------------------------


class TestPlace:
    """Place holds a name and optional coordinates."""

    def test_place_with_name_only(self):
        p = Place(name="downtown")
        assert p.name == "downtown"
        assert p.lat is None
        assert p.lng is None

    def test_place_with_coordinates(self):
        p = Place(name="the coast", lat=34.0, lng=-118.5)
        assert p.name == "the coast"
        assert p.lat == 34.0
        assert p.lng == -118.5


# ---------------------------------------------------------------------------
# SessionStore — persistence within a session (R4.2)
# ---------------------------------------------------------------------------


class TestSessionStorePersistence:
    """Slots persist across turns within a session (R4.2)."""

    def test_get_or_create_returns_same_instance_across_calls(self):
        store = SessionStore()
        state1 = store.get_or_create("session-1")
        state2 = store.get_or_create("session-1")
        assert state1 is state2

    def test_slot_changes_persist_across_turns(self):
        store = SessionStore()
        state = store.get_or_create("session-1")
        state.destination = Place(name="downtown")
        state.intent = "scenic"

        # Simulate next turn — same session retrieves the same state
        retrieved = store.get_or_create("session-1")
        assert retrieved.destination is not None
        assert retrieved.destination.name == "downtown"
        assert retrieved.intent == "scenic"

    def test_different_sessions_are_independent(self):
        store = SessionStore()
        state_a = store.get_or_create("session-a")
        state_b = store.get_or_create("session-b")

        state_a.destination = Place(name="airport")
        assert state_b.destination is None

    def test_has_session_returns_true_for_existing(self):
        store = SessionStore()
        store.get_or_create("session-1")
        assert store.has_session("session-1") is True

    def test_has_session_returns_false_for_unknown(self):
        store = SessionStore()
        assert store.has_session("nonexistent") is False

    def test_get_returns_none_for_unknown_session(self):
        store = SessionStore()
        assert store.get("nonexistent") is None

    def test_get_returns_state_for_existing_session(self):
        store = SessionStore()
        store.get_or_create("session-1")
        assert store.get("session-1") is not None


# ---------------------------------------------------------------------------
# SessionStore — discarding on session end/reset (R6.1, R6.2)
# ---------------------------------------------------------------------------


class TestSessionStoreDiscard:
    """State is discarded on session end/reset (R6.1, R6.2)."""

    def test_discard_removes_session_state(self):
        store = SessionStore()
        state = store.get_or_create("session-1")
        state.destination = Place(name="downtown")

        store.discard("session-1")

        assert store.has_session("session-1") is False
        assert store.get("session-1") is None

    def test_discard_nonexistent_session_is_safe(self):
        store = SessionStore()
        # Should not raise
        store.discard("nonexistent")

    def test_after_discard_new_session_starts_fresh(self):
        store = SessionStore()
        state = store.get_or_create("session-1")
        state.destination = Place(name="downtown")
        state.intent = "fun"
        state.detour_asked = True

        store.discard("session-1")

        # A returning driver starts fresh (R6.2)
        fresh = store.get_or_create("session-1")
        assert fresh.destination is None
        assert fresh.intent is None
        assert fresh.detour_asked is False
        assert fresh.dirty is True

    def test_reset_all_clears_every_session(self):
        store = SessionStore()
        store.get_or_create("session-1")
        store.get_or_create("session-2")
        store.get_or_create("session-3")

        store.reset_all()

        assert store.active_session_count == 0
        assert store.has_session("session-1") is False
        assert store.has_session("session-2") is False
        assert store.has_session("session-3") is False

    def test_discard_does_not_affect_other_sessions(self):
        store = SessionStore()
        store.get_or_create("session-a").destination = Place(name="airport")
        store.get_or_create("session-b").destination = Place(name="beach")

        store.discard("session-a")

        assert store.has_session("session-a") is False
        assert store.get("session-b") is not None
        assert store.get("session-b").destination.name == "beach"


# ---------------------------------------------------------------------------
# No persistence beyond the session (R6.1)
# ---------------------------------------------------------------------------


class TestNoPersistenceBeyondSession:
    """Confirm state is purely in-memory with no external persistence."""

    def test_new_store_has_no_sessions(self):
        store = SessionStore()
        assert store.active_session_count == 0

    def test_store_is_independent_instance(self):
        """Two store instances share nothing — no global/static state."""
        store_a = SessionStore()
        store_b = SessionStore()

        store_a.get_or_create("session-1").destination = Place(name="downtown")

        assert store_b.has_session("session-1") is False
        assert store_b.active_session_count == 0

    def test_active_session_count_tracks_correctly(self):
        store = SessionStore()
        assert store.active_session_count == 0

        store.get_or_create("s1")
        assert store.active_session_count == 1

        store.get_or_create("s2")
        assert store.active_session_count == 2

        store.discard("s1")
        assert store.active_session_count == 1


# ---------------------------------------------------------------------------
# SlotState.update_slot — marks dirty on change (R4.4)
# ---------------------------------------------------------------------------


class TestSlotStateUpdateSlot:
    """update_slot marks dirty when a slot value changes."""

    def test_update_slot_sets_dirty_on_change(self):
        state = SlotState()
        state.dirty = False
        state.update_slot("destination", Place(name="downtown"))
        assert state.dirty is True
        assert state.destination.name == "downtown"

    def test_update_slot_returns_true_on_change(self):
        state = SlotState()
        result = state.update_slot("intent", "scenic")
        assert result is True

    def test_update_slot_returns_false_when_unchanged(self):
        state = SlotState()
        state.intent = "fun"
        state.dirty = False
        result = state.update_slot("intent", "fun")
        assert result is False
        assert state.dirty is False

    def test_update_slot_rejects_invalid_slot_name(self):
        state = SlotState()
        import pytest
        with pytest.raises(AttributeError):
            state.update_slot("nonexistent", "value")

    def test_update_slot_rejects_dirty_as_slot(self):
        """dirty is not an updatable slot — it's managed internally."""
        state = SlotState()
        import pytest
        with pytest.raises(AttributeError):
            state.update_slot("dirty", False)

    def test_mark_clean_clears_dirty_flag(self):
        state = SlotState()
        assert state.dirty is True
        state.mark_clean()
        assert state.dirty is False

    def test_update_after_mark_clean_sets_dirty_again(self):
        state = SlotState()
        state.update_slot("destination", Place(name="airport"))
        state.mark_clean()
        assert state.dirty is False
        state.update_slot("destination", Place(name="beach"))
        assert state.dirty is True
