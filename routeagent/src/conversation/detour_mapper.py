"""
DetourMapper — pure mapping from coarse detour class to base detour budget.

This is the ONLY place plain language becomes a number. The numeric budget is
never surfaced to the driver (R2.3). It centralizes the mapping so it's
testable and auditable.

Requirements: R2.3
Design reference: Components and Interfaces / DetourMapper
"""

from __future__ import annotations

from typing import Literal, Optional

DetourClass = Literal["quick", "some", "lots", "unknown"]

# Mapping table: coarse class → fractional detour budget.
# "unknown" maps to None, meaning "use the base agent's own default."
_DETOUR_BUDGET: dict[str, Optional[float]] = {
    "quick": 0.10,
    "some": 0.25,
    "lots": 0.60,
    "unknown": None,
}


def map_detour(detour_class: DetourClass) -> Optional[float]:
    """
    Map a coarse detour-willingness class to a numeric detour budget.

    Args:
        detour_class: One of "quick", "some", "lots", or "unknown".

    Returns:
        The fractional detour budget (e.g. 0.10 for +10%), or None when the
        class is "unknown" (signals the base agent should use its own default).

    Raises:
        ValueError: If detour_class is not one of the recognised values.
    """
    if detour_class not in _DETOUR_BUDGET:
        raise ValueError(
            f"Invalid detour class '{detour_class}'. "
            f"Expected one of: {', '.join(_DETOUR_BUDGET.keys())}"
        )
    return _DETOUR_BUDGET[detour_class]
