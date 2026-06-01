"""
DialoguePolicy — deterministic decision table over SlotState.

Decides the single next action per turn: ask one clarifying question OR route.
Guarantees at most one question per turn (R2.4) by returning a single action enum.

Requirements: R1.1, R1.2, R1.4, R2.1, R2.2, R2.4, R4.3, R4.4
Design reference: Components and Interfaces / DialoguePolicy
"""

from __future__ import annotations

from enum import Enum, auto

from conversation.slot_state import SlotState


class PolicyAction(Enum):
    """
    The single action the dialogue policy selects for a turn.

    ASK_DESTINATION — destination is missing; ask for it.
    ASK_DETOUR      — intent present, detour unknown, not yet asked; ask once.
    ROUTE_NORMAL    — destination present, no intent; route without shaping.
    ROUTE_SHAPED    — destination + intent + detour resolved; route with shaping.
    """

    ASK_DESTINATION = auto()
    ASK_DETOUR = auto()
    ROUTE_NORMAL = auto()
    ROUTE_SHAPED = auto()


class DialoguePolicy:
    """
    Stateless policy that evaluates the decision table.

    Usage:
        policy = DialoguePolicy()
        action = policy.decide(state)
    """

    def decide(self, state: SlotState) -> PolicyAction:
        """Evaluate the decision table. Delegates to the module-level function."""
        return decide(state)


def decide(state: SlotState) -> PolicyAction:
    """
    Evaluate the decision table and return the single next action.

    Decision table:
    | destination | intent          | detour known? | detour asked? | action          |
    |-------------|-----------------|---------------|---------------|-----------------|
    | missing     | —               | —             | —             | ASK_DESTINATION |
    | present     | none/None       | —             | —             | ROUTE_NORMAL    |
    | present     | scenic/fun/blend| no (unknown)  | no            | ASK_DETOUR      |
    | present     | scenic/fun/blend| no (unknown)  | yes           | ROUTE_SHAPED    |
    | present     | scenic/fun/blend| yes           | —             | ROUTE_SHAPED    |

    Slot change handling (R4.4): when dirty=True after a previous route, the caller
    should re-invoke routing. This function still returns the correct action based on
    current state — the dirty flag is consumed by the caller after routing.

    At most one question per turn is guaranteed because this function returns exactly
    one PolicyAction (R2.4).
    """
    # Row 1: destination missing → ask for it
    if state.destination is None:
        return PolicyAction.ASK_DESTINATION

    # Row 2: destination present, no intent expressed → route normal
    # intent=None means "not expressed"; intent="none" also means no shaping desired
    if state.intent is None or state.intent == "none":
        return PolicyAction.ROUTE_NORMAL

    # Intent is present (scenic, fun, or blend) — check detour status
    # Row 5: detour class is known (quick/some/lots) → route shaped
    if state.detour_class in ("quick", "some", "lots"):
        return PolicyAction.ROUTE_SHAPED

    # Detour class is "unknown"
    # Row 3: not yet asked → ask detour
    if not state.detour_asked:
        return PolicyAction.ASK_DETOUR

    # Row 4: already asked, still unknown → apply default and route shaped
    return PolicyAction.ROUTE_SHAPED
