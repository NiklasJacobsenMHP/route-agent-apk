"""
Route Shaping Agent — Vehicle profile and sporty adjustment.

Provides the VehicleProfile dataclass and functions for applying the sporty
weight adjustment (R7.1) and determining winding-road avoidance behavior (R7.2).

Requirements: R7.1, R7.2
Design reference: Data Models / Default weight presets
"""

from __future__ import annotations

from dataclasses import dataclass

from config import Weights, SPORTY_FUN_WEIGHTS
from models import Intent


@dataclass
class VehicleProfile:
    """
    Caller-supplied vehicle profile.

    Attributes:
        type: Vehicle type string (e.g. "sporty", "standard").
    """

    type: str


def apply_sporty_adjustment(intent: Intent, vehicle: VehicleProfile | None) -> Intent:
    """
    Apply the sporty-profile weight adjustment when conditions are met.

    When vehicle.type == "sporty" and intent.kind == "fun", returns a new Intent
    with weights adjusted per R7.1:
      - curvature +0.15, elevation +0.15
      - nature −0.15, street_quality −0.15

    The adjusted weights are taken from the pre-computed SPORTY_FUN_WEIGHTS constant
    which guarantees sum == 1.0 and no negative components.

    Args:
        intent:  The parsed driving intent.
        vehicle: The caller-supplied vehicle profile, or None.

    Returns:
        The original intent unchanged if conditions are not met, or a new Intent
        with sporty-adjusted weights if vehicle.type == "sporty" and
        intent.kind == "fun".

    Requirements: R7.1
    Design reference: Data Models / Default weight presets
    """
    if vehicle is None:
        return intent
    if vehicle.type != "sporty":
        return intent
    if intent.kind != "fun":
        return intent

    # Apply the pre-computed sporty + fun weights (R7.1).
    adjusted_weights = SPORTY_FUN_WEIGHTS

    # Validate invariants: sum == 1.0 and no component negative.
    # SPORTY_FUN_WEIGHTS is a frozen Weights instance whose __post_init__
    # already validated these, but we assert here for defense-in-depth.
    total = (
        adjusted_weights.curvature
        + adjusted_weights.elevation
        + adjusted_weights.nature
        + adjusted_weights.street_quality
    )
    assert abs(total - 1.0) < 1e-9, f"Adjusted weights must sum to 1.0, got {total}"
    assert adjusted_weights.curvature >= 0.0
    assert adjusted_weights.elevation >= 0.0
    assert adjusted_weights.nature >= 0.0
    assert adjusted_weights.street_quality >= 0.0

    return Intent(
        kind=intent.kind,
        weights=adjusted_weights,
        assumed_default=intent.assumed_default,
    )


def should_avoid_winding_roads(vehicle: VehicleProfile | None) -> bool:
    """
    Determine whether winding-road avoidance should be applied.

    R7.2: Sporty profiles must NEVER have winding-road avoidance set.
    All other profiles (including None / no vehicle) default to True
    (avoidance enabled).

    Args:
        vehicle: The caller-supplied vehicle profile, or None.

    Returns:
        False when vehicle.type == "sporty" (never avoid winding roads).
        True otherwise (default avoidance behavior).

    Requirements: R7.2
    """
    if vehicle is None:
        return True
    if vehicle.type == "sporty":
        return False
    return True
