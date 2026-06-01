"""
SlotState — per-session slot store for the conversational routing layer.

Holds the information collected across dialogue turns within a single session.
Slots persist across turns and are discarded on session end/reset.

Requirements: R4.1, R4.2, R6.1, R6.2
Design reference: Data Models / SlotState
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional


@dataclass
class Place:
    """
    A geographic place reference extracted from dialogue.

    Attributes:
        name: Human-readable place name (e.g. "downtown", "the coast").
        lat:  Latitude, if resolved. None until geocoded.
        lng:  Longitude, if resolved. None until geocoded.
    """

    name: str
    lat: Optional[float] = None
    lng: Optional[float] = None


@dataclass
class SlotState:
    """
    Per-session slot state for the conversational routing layer.

    Tracks all information needed to issue a routing request. The destination
    is the only hard-required slot (R4.1); all others have defaults.

    Attributes:
        destination:  Required — the target place for routing.
        origin:       Optional — may come from context (e.g. current location).
        intent:       Qualitative driving goal, or None if not expressed.
        detour_class: Coarse detour willingness bucket. Defaults to "unknown".
        detour_asked: True once the detour follow-up has been asked (at most once).
        dirty:        True when a slot has changed since the last route invocation;
                      gates re-routing on slot change (R4.4).

    Requirements: R4.1, R4.2, R6.1, R6.2
    Design reference: Data Models / SlotState
    """

    destination: Optional[Place] = None
    origin: Optional[Place] = None
    intent: Optional[Literal["scenic", "fun", "blend", "none"]] = None
    detour_class: Literal["quick", "some", "lots", "unknown"] = "unknown"
    detour_asked: bool = False
    dirty: bool = True

    def update_slot(self, slot_name: str, value) -> bool:
        """
        Update a slot by name, marking dirty if the value actually changed.

        Returns True if the value was changed, False if it was already equal.
        Raises AttributeError if slot_name is not a valid slot.
        """
        if slot_name not in ("destination", "origin", "intent", "detour_class", "detour_asked"):
            raise AttributeError(f"'{slot_name}' is not an updatable slot")
        current = getattr(self, slot_name)
        if current != value:
            setattr(self, slot_name, value)
            self.dirty = True
            return True
        return False

    def mark_clean(self) -> None:
        """
        Clear the dirty flag after a successful route invocation.
        """
        self.dirty = False
