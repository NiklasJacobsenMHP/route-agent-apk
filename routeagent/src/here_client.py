"""
Route Shaping Agent — HERE Routing API v8 client.

`HereClient` is a thin wrapper over the AgentCore Gateway MCP tool that
exposes `GET https://router.hereapi.com/v8/routes` as `here_route`.

Two call modes (HERE v8 constraint: alternatives only returned when no via):
  - Generation pass:  alternatives=6, no via → up to 6 Candidate objects.
  - Reshaping pass:   one or more via params, alternatives omitted → 1 Candidate.

Always requests:
  return=polyline,summary,actions
  spans=streetAttributes,names,length

A 10-second timeout is applied per call (config.HERE_ROUTE_TIMEOUT_S).
On any error or timeout, raises HereRouteError.

The HERE API key is NEVER stored here — it is injected at call time by the
AgentCore Gateway credential provider (R9).

Requirements: R2.1, R2.2, R2.3, R4.6
Design reference: Components and Interfaces / HERE integration via Gateway
"""

from __future__ import annotations

import asyncio
from typing import Any, Callable, Awaitable

import httpx

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from config import HERE_ROUTE_TIMEOUT_S, HERE_LANDUSE_TIMEOUT_S
from models import Action, Candidate, HereRouteError, LandUseResult, RouteSummary, Span
from polyline_decoder import concat_section_polylines


# ---------------------------------------------------------------------------
# Type alias for the injectable HTTP callable
# ---------------------------------------------------------------------------

# The callable receives keyword arguments matching the HERE /v8/routes query
# parameters and returns the parsed JSON response dict.
# Signature: async (params: dict[str, Any]) -> dict[str, Any]
RouteCallable = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

# The callable for HERE Browse/POI proximity queries.
# Signature: async (params: dict[str, Any]) -> dict[str, Any]
LanduseCallable = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


# ---------------------------------------------------------------------------
# Default HTTP implementation using httpx
# ---------------------------------------------------------------------------

async def _default_here_route_call(
    params: dict[str, Any],
    base_url: str = "https://router.hereapi.com",
    timeout_s: int = HERE_ROUTE_TIMEOUT_S,
) -> dict[str, Any]:
    """
    Make a real GET /v8/routes call via httpx.

    The HERE API key is expected to be injected by the AgentCore Gateway as
    the `apiKey` query parameter — it must NOT be passed directly here.

    Raises:
        HereRouteError: On HTTP error status or timeout.
    """
    url = f"{base_url}/v8/routes"
    try:
        async with httpx.AsyncClient(timeout=timeout_s) as client:
            response = await client.get(url, params=params)
    except httpx.TimeoutException as exc:
        raise HereRouteError(
            f"HERE route call timed out after {timeout_s}s",
            cause=exc,
        ) from exc
    except httpx.RequestError as exc:
        raise HereRouteError(
            f"HERE route call failed: {exc}",
            cause=exc,
        ) from exc

    if response.status_code != 200:
        raise HereRouteError(
            f"HERE route call returned HTTP {response.status_code}",
            status_code=response.status_code,
        )

    return response.json()


# ---------------------------------------------------------------------------
# Default HTTP implementation for HERE Browse / POI Proximity API
# ---------------------------------------------------------------------------

async def _default_here_landuse_call(
    params: dict[str, Any],
    base_url: str = "https://browse.search.hereapi.com",
    timeout_s: int = HERE_LANDUSE_TIMEOUT_S,
) -> dict[str, Any]:
    """
    Make a real GET /v1/browse call via httpx.

    The HERE API key is expected to be injected by the AgentCore Gateway as
    the ``apiKey`` query parameter — it must NOT be passed directly here.

    Returns the parsed JSON response dict on success.
    Raises ``httpx.TimeoutException`` or ``httpx.HTTPStatusError`` on failure
    (callers are expected to catch these and return the sentinel).
    """
    url = f"{base_url}/v1/browse"
    async with httpx.AsyncClient(timeout=timeout_s) as client:
        response = await client.get(url, params=params)
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# Response parsing helpers
# ---------------------------------------------------------------------------

def _parse_summary(raw: dict[str, Any]) -> RouteSummary:
    """Parse a HERE section summary dict into a RouteSummary."""
    return RouteSummary(
        duration_s=raw["duration"],
        length_m=raw["length"],
        base_duration_s=raw.get("baseDuration"),
    )


def _parse_spans(raw_spans: list[dict[str, Any]]) -> list[Span]:
    """Parse a list of HERE span dicts into Span objects."""
    spans: list[Span] = []
    for raw in raw_spans:
        names = raw.get("names", [])
        street_attrs = raw.get("streetAttributes", [])
        speed_limit = raw.get("speedLimit")
        spans.append(
            Span(
                offset=raw.get("offset", 0),
                length=raw.get("length"),
                names=names,
                street_attributes=street_attrs,
                speed_limit=int(speed_limit) if speed_limit is not None else None,
            )
        )
    return spans


def _parse_actions(raw_actions: list[dict[str, Any]]) -> list[Action]:
    """Parse a list of HERE action dicts into Action objects."""
    actions: list[Action] = []
    for raw in raw_actions:
        actions.append(
            Action(
                action=raw.get("action", ""),
                duration=raw.get("duration"),
                length=raw.get("length"),
                instruction=raw.get("instruction"),
                offset=raw.get("offset"),
            )
        )
    return actions


def _parse_route(route: dict[str, Any]) -> Candidate:
    """
    Parse a single HERE route object into a Candidate.

    HERE routes contain one or more sections; we aggregate across all sections
    to produce a single Candidate. The geometry, spans, and actions are joined
    across every section so the Candidate covers the whole route. A route is
    split into multiple sections whenever ``via`` waypoints are injected (the
    reshaping pass), so taking only the first section would drop every leg after
    the first.

    For the summary, we sum duration and length across all sections.
    """
    sections = route.get("sections", [])
    if not sections:
        raise HereRouteError("HERE route response contains a route with no sections")

    # Join the polyline across all sections. Single-section routes (the common
    # generation-pass case) pass through byte-for-byte unchanged (R5.2).
    section_polylines = [s.get("polyline", "") for s in sections]
    if not any(p for p in section_polylines):
        raise HereRouteError("HERE route response missing polyline in section")
    try:
        polyline = concat_section_polylines(section_polylines)
    except ValueError as exc:
        raise HereRouteError(f"Failed to join section polylines: {exc}") from exc

    # Aggregate summary across all sections
    total_duration = 0
    total_length = 0
    base_duration = 0
    for section in sections:
        summary_raw = section.get("summary", {})
        total_duration += summary_raw.get("duration", 0)
        total_length += summary_raw.get("length", 0)
        base_duration += summary_raw.get("baseDuration", summary_raw.get("duration", 0))

    summary = RouteSummary(
        duration_s=total_duration,
        length_m=total_length,
        base_duration_s=base_duration if base_duration != total_duration else None,
    )

    # Concatenate spans and actions from all sections
    all_spans: list[Span] = []
    all_actions: list[Action] = []
    for section in sections:
        all_spans.extend(_parse_spans(section.get("spans", [])))
        all_actions.extend(_parse_actions(section.get("actions", [])))

    return Candidate(
        polyline=polyline,
        points=[],  # Populated by the polyline decoder (task 1.3)
        summary=summary,
        spans=all_spans,
        actions=all_actions,
    )


# ---------------------------------------------------------------------------
# HereClient
# ---------------------------------------------------------------------------

class HereClient:
    """
    Thin wrapper over the AgentCore Gateway MCP tool for HERE Routing API v8
    and HERE Browse/POI Proximity API v1.

    The client accepts injectable callables so that tests can run without real
    HERE API calls. In production the default httpx implementations are used,
    which call through the AgentCore Gateway.

    Args:
        route_callable: Optional async callable with signature
            ``async (params: dict) -> dict``.
            Defaults to the httpx-based routing implementation.
        landuse_callable: Optional async callable with signature
            ``async (params: dict) -> dict``.
            Defaults to the httpx-based Browse/POI implementation.
        timeout_s: Per-call timeout in seconds for routing calls. Defaults to
            ``config.HERE_ROUTE_TIMEOUT_S`` (10 s).
        landuse_timeout_s: Per-call timeout in seconds for land-use calls.
            Defaults to ``config.HERE_LANDUSE_TIMEOUT_S`` (5 s).
    """

    #: Fixed query parameters sent on every routing call.
    _RETURN_FIELDS = "polyline,elevation,summary,actions"
    _SPANS_FIELDS = "streetAttributes,names,length,speedLimit"
    _TRANSPORT_MODE = "car"

    #: HERE category IDs for nature features (parks, forest, water).
    #: Used by landuse() to filter Browse API results.
    _NATURE_CATEGORIES = "300-3000-0025,350-3500-0000,080-0000-0000"

    def __init__(
        self,
        route_callable: RouteCallable | None = None,
        landuse_callable: LanduseCallable | None = None,
        timeout_s: int = HERE_ROUTE_TIMEOUT_S,
        landuse_timeout_s: int = HERE_LANDUSE_TIMEOUT_S,
    ) -> None:
        self._route_callable: RouteCallable = route_callable or (
            lambda params: _default_here_route_call(params, timeout_s=timeout_s)
        )
        self._landuse_callable: LanduseCallable = landuse_callable or (
            lambda params: _default_here_landuse_call(params, timeout_s=landuse_timeout_s)
        )
        self._timeout_s = timeout_s
        self._landuse_timeout_s = landuse_timeout_s

    async def route(
        self,
        origin: str,
        dest: str,
        via: list[str] | None = None,
        alternatives: int = 0,
        avoid_features: list[str] | None = None,
        routing_mode: str | None = None,
    ) -> list[Candidate]:
        """
        Call the HERE Routing API and return a list of Candidate objects.

        Generation mode (no via):
            Pass ``alternatives=6`` to request up to 6 route alternatives.
            Returns between 1 and 6 Candidate objects (R2.2).

        Reshaping mode (via provided):
            HERE v8 returns exactly one route when via waypoints are present.
            Returns a list containing exactly 1 Candidate.

        Args:
            origin:         Origin waypoint as ``"lat,lng"`` string.
            dest:           Destination waypoint as ``"lat,lng"`` string.
            via:            Optional list of intermediate waypoints as ``"lat,lng"``
                            strings. When provided, alternatives must be 0 (HERE v8
                            constraint).
            alternatives:   Number of alternative routes to request (generation mode
                            only). Must be 0 when via is provided.
            avoid_features: Optional list of HERE features to avoid (e.g.
                            ``["controlledAccess", "motorway"]``). Used to force
                            non-highway routes for scenic/fun intents.
            routing_mode:   Optional routing mode override (e.g. ``"short"`` for
                            shorter but windier routes).

        Returns:
            List of Candidate objects (1–6 for generation, exactly 1 for reshaping).

        Raises:
            HereRouteError: On any HTTP error, network error, timeout, or
                            malformed response.
        """
        # Build query parameters
        params: dict[str, Any] = {
            "origin": origin,
            "destination": dest,
            "return": self._RETURN_FIELDS,
            "spans": self._SPANS_FIELDS,
            "transportMode": self._TRANSPORT_MODE,
        }

        # Add avoid features (e.g. controlledAccess for scenic/fun routes)
        if avoid_features:
            params["avoid[features]"] = ",".join(avoid_features)

        # Add routing mode override (e.g. "short" for windier routes)
        if routing_mode:
            params["routingMode"] = routing_mode

        if via:
            # Reshaping mode: inject via waypoints; alternatives must not be set
            # (HERE v8 constraint: alternatives only returned when no via).
            params["via"] = via
        else:
            # Generation mode: request alternatives
            if alternatives > 0:
                params["alternatives"] = alternatives

        # Call with timeout guard
        try:
            raw = await asyncio.wait_for(
                self._route_callable(params),
                timeout=self._timeout_s,
            )
        except asyncio.TimeoutError as exc:
            raise HereRouteError(
                f"HERE route call timed out after {self._timeout_s}s",
                cause=exc,
            ) from exc
        except HereRouteError:
            raise
        except Exception as exc:
            raise HereRouteError(
                f"HERE route call failed: {exc}",
                cause=exc,
            ) from exc

        # Parse response
        routes = raw.get("routes", [])
        if not routes:
            raise HereRouteError(
                "HERE route response contained no routes",
            )

        candidates: list[Candidate] = []
        for route in routes:
            try:
                candidates.append(_parse_route(route))
            except HereRouteError:
                raise
            except Exception as exc:
                raise HereRouteError(
                    f"Failed to parse HERE route response: {exc}",
                    cause=exc,
                ) from exc

        return candidates

    async def landuse(
        self,
        lat: float,
        lng: float,
        radius_m: int = 2000,
        categories: str | None = None,
    ) -> LandUseResult:
        """
        Query the HERE Browse/POI Proximity API for features near a point.

        Queries for POIs within ``radius_m`` metres of the given coordinates.
        By default queries for nature features (parks, forest, water). Pass
        custom ``categories`` to search for different POI types.

        A 5-second timeout is applied (``config.HERE_LANDUSE_TIMEOUT_S``).  On
        timeout or any error the sentinel ``LandUseResult.unavailable()`` is
        returned — this method never raises.

        Args:
            lat:        Latitude of the query point.
            lng:        Longitude of the query point.
            radius_m:   Search radius in metres (default 2000; matches the
                        scorer's nature-proximity normalization radius).
            categories: Comma-separated HERE category IDs to search for.
                        Defaults to nature categories if not provided.

        Returns:
            ``LandUseResult`` with ``is_available=True`` and parsed POI items on
            success, or ``LandUseResult.unavailable()`` on timeout / error.
        """
        # HERE Browse v1 has no `circle` parameter; the circular area filter is
        # passed via `in=circle:{lat},{lng};r={meters}`. Sending `circle=...`
        # makes the API reject the request with 400 Bad Request, which is why
        # nature data was previously always unavailable.
        params: dict[str, Any] = {
            "at": f"{lat},{lng}",
            "categories": categories or self._NATURE_CATEGORIES,
            "limit": 20,
            "in": f"circle:{lat},{lng};r={radius_m}",
        }

        try:
            raw = await asyncio.wait_for(
                self._landuse_callable(params),
                timeout=self._landuse_timeout_s,
            )
        except Exception:
            return LandUseResult.unavailable()

        items: list[dict] = raw.get("items", [])
        return LandUseResult(items=items, is_available=True)
