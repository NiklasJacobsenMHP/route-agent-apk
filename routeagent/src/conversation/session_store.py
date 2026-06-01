"""
SessionStore — in-memory, session-scoped store for SlotState instances.

Provides get/create/update/discard operations keyed by session ID.
State is held only in memory and is discarded when the session ends,
the store is reset, or the process terminates. No persistence beyond
the session lifetime.

Requirements: R4.2, R6.1, R6.2
Design reference: Data Models / SlotState, Architecture
"""

from __future__ import annotations

from conversation.slot_state import SlotState


class SessionStore:
    """
    In-memory store mapping session IDs to their SlotState.

    All state lives in a plain dict — no disk, no database, no serialization.
    This guarantees R6.1 (session-scoped only) and R6.2 (discarded on end/reset).
    """

    def __init__(self) -> None:
        self._sessions: dict[str, SlotState] = {}

    def get(self, session_id: str) -> SlotState | None:
        """
        Return the SlotState for a session, or None if no state exists.
        """
        return self._sessions.get(session_id)

    def get_or_create(self, session_id: str) -> SlotState:
        """
        Return existing SlotState for the session, or create a fresh one.

        A new SlotState starts with all defaults (destination=None, dirty=True).
        """
        if session_id not in self._sessions:
            self._sessions[session_id] = SlotState()
        return self._sessions[session_id]

    def discard(self, session_id: str) -> None:
        """
        Discard all slot state for a session (R6.2).

        Called on session end, explicit reset, inactivity timeout, or shutdown.
        After discard, a returning driver starts fresh with no prior slots.
        """
        self._sessions.pop(session_id, None)

    def reset_all(self) -> None:
        """
        Discard all sessions. Used on system shutdown or global reset.
        """
        self._sessions.clear()

    def has_session(self, session_id: str) -> bool:
        """
        Check whether a session currently has stored state.
        """
        return session_id in self._sessions

    @property
    def active_session_count(self) -> int:
        """
        Number of sessions currently holding state.
        """
        return len(self._sessions)
