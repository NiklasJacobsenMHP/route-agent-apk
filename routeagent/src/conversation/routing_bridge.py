"""
RoutingBridge — invokes the base routing agent exactly once per resolved slot set.

Maps collected slots (destination, origin, intent, detour budget) into the base
agent's request interface. Captures advisories from the response for relay to
ResponsePhraser.

Key invariants:
- Exactly ONE invocation per resolved slot set (R5.1).
- NEVER invoked while a clarifying question is outstanding (R5.2) — enforced by
  the caller (ConversationManager) which only calls the bridge when DialoguePolicy
  returns ROUTE_NORMAL or ROUTE_SHAPED.
- After successful routing, marks SlotState as clean (dirty=False).

Requirements: R5.1, R5.2, R5.3
Design reference: Correctness Properties / Property 3
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable, Optional, Protocol

from config import DETOUR_BUDGET, WEIGHT_PRESETS, Weights
from conversation.detour_mapper import map_detour
from conversation.slot_state import Place, SlotState
from models import Advisory, ScoredCandidate

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

# Geocoder: resolves a Place to a "lat,lng" string.
Geocoder = Callable[[Place], Awaitable[str]]


class OrchestratorProtocol(Protocol):
    """Protocol for the base routing agent's run method."""

    async def run(
        self,
        origin: str,
        dest: str,
        weights: Weights,
        intent_kind: str | None = None,
        max_detour: float = DETOUR_BUDGET,
        **kwargs: Any,
    ) -> "ScoredCandidate | dict[str, Any]": ...


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class BridgeResult:
    """
    Structured result from a routing bridge invocation.

    Attributes:
        success:     True if the base agent returned a scored route.
        route:       The ScoredCandidate on success, None on failure.
        scores:      Per-axis scores dict (from ScoredCandidate.scores) on success.
        advisories:  List of Advisory objects captured from the response (may be empty).
        error:       Error information dict on failure, None on success.
    """

    success: bool
    route: Optional[ScoredCandidate] = None
    scores: Optional[dict[str, float]] = None
    advisories: list[Advisory] = field(default_factory=list)
    error: Optional[dict[str, Any]] = None


# ---------------------------------------------------------------------------
# Default geocoder (passthrough using lat/lng if available, name otherwise)
# ---------------------------------------------------------------------------


async def _default_geocoder(place: Place) -> str:
    """
    Default geocoder: uses lat/lng if available, otherwise returns the name.

    In production, this should be replaced with a real geocoding service.
    """
    if place.lat is not None and place.lng is not None:
        return f"{place.lat},{place.lng}"
    # Placeholder: return name as-is. A real implementation would call a
    # geocoding API here.
    return place.name


# ---------------------------------------------------------------------------
# RoutingBridge
# ---------------------------------------------------------------------------


class RoutingBridge:
    """
    Bridge between the conversational layer and the base routing agent.

    Accepts the Orchestrator (or any callable matching OrchestratorProtocol) and
    an optional geocoder as dependency injections for testability.

    Usage:
        bridge = RoutingBridge(orchestrator=my_orchestrator)
        result = await bridge.invoke(slot_state)
    """

    def __init__(
        self,
        orchestrator: Any,
        geocoder: Optional[Geocoder] = None,
    ) -> None:
        """
        Args:
            orchestrator: The base routing agent instance (must have an async
                          `run()` method matching OrchestratorProtocol).
            geocoder:     Optional async function that resolves a Place to a
                          "lat,lng" string. Defaults to using Place.lat/lng if
                          available, or Place.name as a passthrough.
        """
        self._orchestrator = orchestrator
        self._geocoder = geocoder or _default_geocoder

    async def invoke(self, state: SlotState) -> BridgeResult:
        """
        Invoke the base routing agent exactly once for the resolved slot set.

        Preconditions (enforced by caller, not re-checked here):
        - state.destination is not None
        - DialoguePolicy returned ROUTE_NORMAL or ROUTE_SHAPED

        Steps:
        1. Geocode origin and destination to "lat,lng" strings.
        2. Map intent to weights and intent_kind.
        3. Map detour_class to numeric max_detour.
        4. Call orchestrator.run() exactly once.
        5. Capture advisories from the response (additive — skip if absent).
        6. Mark state clean on success.

        Args:
            state: The resolved SlotState with at least destination filled.

        Returns:
            BridgeResult with route data, scores, advisories, or error info.
        """
        # --- 1. Resolve coordinates ---
        if state.destination is None:
            return BridgeResult(
                success=False,
                error={"error": "missing_destination", "message": "Destination slot is required"},
            )

        dest_str = await self._geocoder(state.destination)

        # Origin: use provided origin or fall back to a default
        if state.origin is not None:
            origin_str = await self._geocoder(state.origin)
        else:
            # If no origin is available, this is an error state that should
            # have been caught by the dialogue policy. Return error gracefully.
            return BridgeResult(
                success=False,
                error={"error": "missing_origin", "message": "Origin is required for routing"},
            )

        # --- 2. Map intent to weights and intent_kind ---
        intent_kind, weights = self._resolve_intent(state.intent)

        # --- 3. Map detour class to numeric budget ---
        max_detour = self._resolve_detour(state.detour_class)

        # --- 4. Invoke orchestrator exactly once ---
        logger.info(
            f"RoutingBridge: invoking orchestrator — "
            f"origin={origin_str}, dest={dest_str}, "
            f"intent_kind={intent_kind}, max_detour={max_detour}"
        )

        result = await self._orchestrator.run(
            origin=origin_str,
            dest=dest_str,
            weights=weights,
            intent_kind=intent_kind,
            max_detour=max_detour,
        )

        # --- 5. Process result ---
        if isinstance(result, dict):
            # Error response from orchestrator
            return BridgeResult(
                success=False,
                error=result,
            )

        # Success: result is a ScoredCandidate
        advisories = self._extract_advisories(result)

        # --- 6. Mark state clean after successful routing ---
        state.mark_clean()

        return BridgeResult(
            success=True,
            route=result,
            scores=result.scores,
            advisories=advisories,
        )

    @staticmethod
    def _resolve_intent(
        intent: Optional[str],
    ) -> tuple[Optional[str], Weights]:
        """
        Map the slot intent to the orchestrator's intent_kind and Weights.

        - None or "none" → no shaping (blend weights, intent_kind=None for normal route)
        - "scenic", "fun", "blend" → corresponding preset weights
        """
        if intent is None or intent == "none":
            # Normal route: use blend weights but no intent_kind
            return None, WEIGHT_PRESETS["blend"]

        # Intent-driven route
        intent_kind = intent
        weights = WEIGHT_PRESETS.get(intent, WEIGHT_PRESETS["blend"])
        return intent_kind, weights

    @staticmethod
    def _resolve_detour(detour_class: str) -> float:
        """
        Map the detour class to a numeric max_detour value.

        Uses DetourMapper. If the class maps to None (unknown), falls back to
        the global DETOUR_BUDGET default.
        """
        budget = map_detour(detour_class)
        if budget is None:
            return DETOUR_BUDGET
        # DetourMapper returns a fractional addition (e.g. 0.25 for +25%).
        # The orchestrator expects a multiplier (e.g. 1.25 for +25%).
        return 1.0 + budget

    @staticmethod
    def _extract_advisories(result: ScoredCandidate) -> list[Advisory]:
        """
        Extract advisories from the routing result.

        Advisory relay is additive: if no advisories field is present in the
        response, skip relay and proceed (per steering file guidance).
        """
        # ScoredCandidate doesn't directly carry advisories — they come from
        # the AdvisoryResult which is attached by the advisory stage.
        # Check for an advisory_result attribute (added by the advisory pipeline).
        advisory_result = getattr(result, "advisory_result", None)
        if advisory_result is not None and hasattr(advisory_result, "advisories"):
            return list(advisory_result.advisories)
        return []
