"""
Route Shaping Agent — Advisory utilities.

Shared predicates and helpers for the vehicle & environment awareness checks.

Requirements: R1.3, R2.4
Design reference: Architecture / Fun-oriented determination
"""

from __future__ import annotations

from models import Intent


def is_fun_oriented(intent: Intent) -> bool:
    """
    Determine whether a route intent is fun-oriented.

    A route is fun-oriented when:
      - intent.kind == "fun", OR
      - intent.kind == "blend" AND weights.curvature + weights.elevation > 0.5

    This predicate gates all advisory checks: weather and thermal checks run
    only for fun-oriented routes.

    Args:
        intent: The parsed driving intent.

    Returns:
        True if the route is fun-oriented, False otherwise.

    Requirements: R1.3, R2.4
    Design reference: Architecture / Fun-oriented determination
    """
    if intent.kind == "fun":
        return True

    if intent.kind == "blend":
        curvature_plus_elevation = intent.weights.curvature + intent.weights.elevation
        return curvature_plus_elevation > 0.5

    return False
