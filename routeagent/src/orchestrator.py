"""
Route Shaping Agent — Orchestrator.

Implements the generate→score→reshape control loop. This module coordinates
HereClient (candidate generation) and RouteScorer (deterministic scoring) to
select the best route for a given intent.

For scenic and fun intents, the orchestrator uses "active route shaping":
it proactively discovers interesting via-waypoints BEFORE requesting the route
from HERE, rather than passively picking from HERE's alternatives.

Requirements: R2.1, R2.2, R2.3, R3.1, R3.2, R4.1, R4.2, R4.3, R4.4, R4.5, R4.6
Design reference: Architecture / Reshaping loop (Orchestrator)
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable, Awaitable

from config import DETOUR_BUDGET, MAX_ITERS, SAMPLE_SPACING_M, SCORE_THRESHOLD, Weights
from here_client import HereClient
from models import Candidate, HereRouteError, LandUseResult, ScoredCandidate
from polyline_decoder import decode_into_candidate
from reshaping import choose_via_points, rank_areas_by_segment_score
from scorer import RouteScorer, sample_points_along_route
from waypoint_discovery import discover_fun_waypoints, discover_scenic_waypoints

logger = logging.getLogger(__name__)

# Maximum number of nature sample points per route to limit latency.
_MAX_NATURE_SAMPLES = 5


# ---------------------------------------------------------------------------
# Stopover / via-point helpers
# ---------------------------------------------------------------------------


def _parse_latlng(value: str) -> tuple[float, float] | None:
    """Parse a ``"lat,lng"`` string into a (lat, lng) tuple, or None if malformed."""
    try:
        lat_str, lng_str = value.split(",")
        return (float(lat_str), float(lng_str))
    except (ValueError, AttributeError):
        return None


def _progress_fraction(
    origin: tuple[float, float],
    dest: tuple[float, float],
    point: tuple[float, float],
) -> float:
    """Scalar projection of ``point`` onto the origin→dest vector (lat/lng space).

    Used only to order via-points along the corridor so HERE routes forward
    instead of doubling back. An exact geodesic projection is unnecessary for
    ordering at these scales.
    """
    dlat = dest[0] - origin[0]
    dlng = dest[1] - origin[1]
    denom = dlat * dlat + dlng * dlng
    if denom == 0:
        return 0.0
    return ((point[0] - origin[0]) * dlat + (point[1] - origin[1]) * dlng) / denom


def _combine_stopovers_with_via(
    stopovers: list[str] | None,
    shaping_via: list[str] | None,
    origin: str,
    dest: str,
) -> list[str]:
    """Merge mandatory user stopovers with shaping via-points into one via list.

    User stopovers are always retained, kept in the order the driver entered
    them. Shaping via-points (discovered scenic/fun waypoints or reshaping
    targets) are slotted in by their position along the origin→dest corridor so
    the route flows forward rather than doubling back.

    When there are no stopovers, the shaping via-points are returned unchanged —
    so routes without stopovers behave exactly as before.
    """
    stopovers = list(stopovers or [])
    shaping_via = list(shaping_via or [])
    if not stopovers:
        return shaping_via

    o = _parse_latlng(origin)
    d = _parse_latlng(dest)
    if o is None or d is None:
        # Can't order without valid endpoints; honour stopovers first.
        return stopovers + shaping_via

    # Stopovers keep the driver's order. Each gets a non-decreasing projection
    # key so two stopovers can never swap, even when the straight-line
    # projection of a later stop falls behind an earlier one.
    stop_items: list[tuple[float, int, str]] = []
    running = float("-inf")
    for s in stopovers:
        coord = _parse_latlng(s)
        frac = _progress_fraction(o, d, coord) if coord else running
        running = max(running, frac)
        stop_items.append((running, 0, s))

    # Shaping via-points slot in by their own projection. Tie-break (kind=1)
    # places them after a stopover sharing the same position.
    via_items: list[tuple[float, int, str]] = []
    for v in shaping_via:
        coord = _parse_latlng(v)
        if coord is None:
            continue
        via_items.append((_progress_fraction(o, d, coord), 1, v))

    combined = stop_items + via_items
    combined.sort(key=lambda t: (t[0], t[1]))
    return [value for _, _, value in combined]


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class Orchestrator:
    """Coordinates candidate generation, scoring, and (later) reshaping.

    Dependencies are injected so that tests can supply mocks without touching
    the network.

    Args:
        here_client: An instance of HereClient (or compatible mock).
        scorer:      An instance of RouteScorer.
    """

    def __init__(
        self,
        here_client: HereClient,
        scorer: RouteScorer,
        score_threshold: float = SCORE_THRESHOLD,
        max_iters: int = MAX_ITERS,
    ) -> None:
        self._here_client = here_client
        self._scorer = scorer
        self._score_threshold = score_threshold
        self._max_iters = max_iters

    async def _fetch_nature_samples(self, candidate: Candidate) -> list[LandUseResult]:
        """Fetch nature proximity data for sample points along a candidate route.

        Samples up to _MAX_NATURE_SAMPLES points along the route and queries
        the HERE Browse API for nature POIs near each point in parallel.

        Args:
            candidate: A decoded Candidate with populated ``points``.

        Returns:
            List of LandUseResult objects, one per sample point.
        """
        if not candidate.points:
            return []

        # Sample points along the route
        all_samples = sample_points_along_route(candidate.points, SAMPLE_SPACING_M)

        # Limit to _MAX_NATURE_SAMPLES to keep latency reasonable
        if len(all_samples) > _MAX_NATURE_SAMPLES:
            # Evenly space the samples across the route
            step = len(all_samples) / _MAX_NATURE_SAMPLES
            samples = [all_samples[int(i * step)] for i in range(_MAX_NATURE_SAMPLES)]
        else:
            samples = all_samples

        if not samples:
            return []

        # Query nature POIs for each sample point in parallel
        tasks = [
            self._here_client.landuse(lat=pt[0], lng=pt[1], radius_m=2000)
            for pt in samples
        ]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Filter out exceptions and non-LandUseResult values
        valid_results: list[LandUseResult] = []
        for r in results:
            if isinstance(r, LandUseResult):
                valid_results.append(r)
            elif isinstance(r, BaseException):
                valid_results.append(LandUseResult.unavailable())
            else:
                # Unexpected return type (e.g. from mocks) — treat as unavailable
                valid_results.append(LandUseResult.unavailable())

        return valid_results

    async def generation_pass(
        self,
        origin: str,
        dest: str,
        weights: Weights,
        elevation_data: list[float] | None = None,
        sample_results_fn: Callable[[Candidate], Awaitable[list[LandUseResult]] | list[LandUseResult] | None] | None = None,
        intent_kind: str | None = None,
        stopovers: list[str] | None = None,
    ) -> ScoredCandidate | dict[str, Any]:
        """Execute the generation pass: retrieve, decode, score, and select.

        1. Calls HereClient.route(origin, dest, alternatives=6) to get up to
           6 candidates.
        2. Decodes each candidate's polyline into (lat, lng) points.
        3. Scores each candidate using RouteScorer.score().
        4. Returns the ScoredCandidate with the highest total score.

        On HereRouteError, returns a structured error dict immediately (R2.3).

        Args:
            origin:           Origin waypoint as "lat,lng" string.
            dest:             Destination waypoint as "lat,lng" string.
            weights:          Weight vector for scoring.
            elevation_data:   Elevation values per polyline point, or None for
                              degraded fallback (0.5).
            sample_results_fn: Optional async/sync callable that takes a decoded
                              Candidate and returns a list of LandUseResult for
                              nature scoring. If None, nature falls back to 0.5.
            intent_kind:      The classified intent ("scenic", "fun", "blend").
                              Used to determine route avoidance features.
            stopovers:        Optional mandatory user stopovers as ``"lat,lng"``
                              strings. When present they are passed to HERE as
                              via-points; HERE v8 then returns a single route
                              (alternatives are suppressed when via is set).

        Returns:
            ScoredCandidate on success, or a structured error dict on failure:
            ``{"error": "route_retrieval_failed", "message": "..."}``.
        """
        # Determine avoid features based on intent
        # For scenic intents, avoid motorways to get greener, more interesting roads
        # For fun intents, DON'T avoid highways — some are fun (Autobahn curves)
        # Instead, fun relies on the active waypoint discovery to route through hills
        avoid_features = None
        routing_mode = None
        if intent_kind == "scenic":
            avoid_features = ["controlledAccessHighway"]
            routing_mode = "short"  # Prefer shorter (scenic back-roads) over fastest
        elif intent_kind == "fun":
            # Fun routes: no highway avoidance, but prefer shorter routes
            # which tend to be windier mountain roads
            routing_mode = "short"

        # --- 1. Retrieve candidates from HERE ---
        # Mandatory stopovers become via-points. With via set, HERE v8 returns a
        # single route (no alternatives), but the route is guaranteed to pass
        # through the driver's stops.
        via = _combine_stopovers_with_via(stopovers, None, origin, dest) or None
        try:
            candidates = await self._here_client.route(
                origin=origin,
                dest=dest,
                via=via,
                alternatives=6,
                avoid_features=avoid_features,
                routing_mode=routing_mode,
            )
        except HereRouteError as exc:
            return {
                "error": "route_retrieval_failed",
                "message": str(exc),
            }

        # --- 2. Decode polylines ---
        decoded_candidates: list[Candidate] = []
        for candidate in candidates:
            decoded = decode_into_candidate(candidate)
            decoded_candidates.append(decoded)

        # --- 3. Score each candidate ---
        scored: list[ScoredCandidate] = []
        for candidate in decoded_candidates:
            # Resolve sample_results for nature scoring
            sample_results: list[LandUseResult] | None = None
            if sample_results_fn is not None:
                result = sample_results_fn(candidate)
                # Support both async and sync callables
                if hasattr(result, "__await__"):
                    sample_results = await result
                else:
                    sample_results = result
            else:
                # Wire real nature data from HERE Browse API
                try:
                    sample_results = await self._fetch_nature_samples(candidate)
                except Exception as exc:
                    logger.warning(f"Nature sampling failed: {exc}")
                    sample_results = None

            # Use candidate's own elevation_data (from 3D polyline decoding)
            # unless explicitly overridden via the elevation_data parameter
            effective_elevation = elevation_data if elevation_data is not None else candidate.elevation_data

            scored_candidate = self._scorer.score(
                candidate,
                weights,
                elevation_data=effective_elevation,
                sample_results=sample_results,
                intent_kind=intent_kind,
            )
            scored.append(scored_candidate)

        # --- 4. Select the best by total score ---
        best = max(scored, key=lambda sc: sc.scores["total"])
        return best

    async def reshape_loop(
        self,
        origin: str,
        dest: str,
        weights: Weights,
        initial_best: ScoredCandidate,
        scored_candidates: list[ScoredCandidate],
        intent_kind: str | None = None,
        stopovers: list[str] | None = None,
    ) -> ScoredCandidate:
        """Execute the iterative reshaping loop.

        Starting from the initial best candidate, attempts to improve the route
        by injecting via waypoints into areas with the most room for improvement.
        The loop respects two stop conditions:
          - Early exit: score(best) >= SCORE_THRESHOLD
          - Budget exhausted: iters == MAX_ITERS

        On HereRouteError during reshaping, the loop breaks immediately,
        retaining the current best without consuming the iteration budget (R4.6).

        The best candidate's score is non-decreasing across passes (Property 3:
        Best-Retained Monotonicity).

        Args:
            origin:            Origin waypoint as "lat,lng" string.
            dest:              Destination waypoint as "lat,lng" string.
            weights:           Weight vector for scoring.
            initial_best:      The best ScoredCandidate from the generation pass.
            scored_candidates: All scored candidates from the generation pass
                               (used for area ranking).

        Returns:
            The best ScoredCandidate found across all passes (generation + reshaping).

        Requirements: R4.1, R4.2, R4.3, R4.4, R4.5, R4.6
        Design reference: Data Models / Reshaping loop, Correctness Properties / Property 3, 4
        """
        best = initial_best
        iters = 0

        while best.scores["total"] < self._score_threshold and iters < self._max_iters:
            # Rank areas by segment score (best-available selector, R4.1)
            areas = rank_areas_by_segment_score(scored_candidates, weights)

            # Select top 1–3 via points
            fastest_length_m = float(best.candidate.summary.length_m)
            via_points = choose_via_points(
                ranked_areas=areas,
                origin=origin,
                dest=dest,
                fastest_length_m=fastest_length_m,
            )

            # No usable via points → break (no geometry to improve with).
            # The current best already routes through any mandatory stopovers
            # (it came from the generation pass), so breaking here retains them.
            if not via_points:
                logger.debug("Reshaping loop: no usable via points, breaking.")
                break

            # Merge mandatory stopovers with the reshaping via-points so the
            # improved route still passes through the driver's stops.
            shaped_via = _combine_stopovers_with_via(stopovers, via_points, origin, dest)

            # Call HERE in reshaping mode (single candidate)
            try:
                shaped_candidates = await self._here_client.route(
                    origin=origin,
                    dest=dest,
                    via=shaped_via,
                )
            except HereRouteError:
                # R4.6: abandon iteration, retain best, don't burn budget
                logger.debug("Reshaping loop: HereRouteError, abandoning iteration.")
                break

            # Decode and score the shaped candidate
            if shaped_candidates:
                raw_candidate = shaped_candidates[0]
                decoded = decode_into_candidate(raw_candidate)

                # Fetch nature samples for the reshaped route
                sample_results: list[LandUseResult] | None = None
                try:
                    sample_results = await self._fetch_nature_samples(decoded)
                except Exception as exc:
                    logger.warning(f"Nature sampling failed in reshape: {exc}")

                shaped_scored = self._scorer.score(
                    decoded, weights,
                    elevation_data=decoded.elevation_data,
                    sample_results=sample_results,
                    intent_kind=intent_kind,
                )

                # Update best only if new candidate scores strictly higher
                # (Property 3: Best-Retained Monotonicity)
                if shaped_scored.scores["total"] > best.scores["total"]:
                    best = shaped_scored

            # Successful iteration — increment counter
            iters += 1

        return best

    async def run(
        self,
        origin: str,
        dest: str,
        weights: Weights,
        elevation_data: list[float] | None = None,
        sample_results_fn: Callable[[Candidate], Awaitable[list[LandUseResult]] | list[LandUseResult] | None] | None = None,
        intent_kind: str | None = None,
        max_detour: float = DETOUR_BUDGET,
        stopovers: list[str] | None = None,
    ) -> ScoredCandidate | dict[str, Any]:
        """Full orchestration: active waypoint discovery + generation + reshaping.

        For scenic and fun intents, uses "active route shaping":
        1. Get a baseline fastest route to know the fastest distance/time
        2. Discover interesting via-waypoints based on intent
        3. Request the shaped route WITH those via-waypoints
        4. Score and return the best candidate

        For "blend" intent, uses the standard generation pass (alternatives).

        Args:
            origin:           Origin waypoint as "lat,lng" string.
            dest:             Destination waypoint as "lat,lng" string.
            weights:          Weight vector for scoring.
            elevation_data:   Elevation values per polyline point, or None.
            sample_results_fn: Optional callable for nature scoring data.
            intent_kind:      The classified intent ("scenic", "fun", "blend").
            max_detour:       Maximum allowed route distance as multiplier of
                              fastest route (default: DETOUR_BUDGET = 1.40).
            stopovers:        Optional mandatory user stopovers as ``"lat,lng"``
                              strings. Every route candidate is forced through
                              these in order; shaping waypoints are added around
                              them rather than replacing them.

        Returns:
            ScoredCandidate on success, or a structured error dict on failure.

        .. note:: **Memory Extension Seam (NOT implemented in v1)**

            In a future version, per-driver preference data from AgentCore Memory
            could be injected here as an optional parameter, e.g.::

                driver_preferences: DriverPreferences | None = None

            This would allow the weight vector to be adjusted based on historical
            driver behaviour (e.g. a driver who always picks curvy routes would get
            a curvature boost). The integration would work as follows:

            1. **Injection point:** An optional ``driver_preferences`` parameter on
               ``run()`` (and/or ``generation_pass()``) carrying learned weight
               adjustments retrieved from AgentCore Memory before the call.

            2. **Weight modification:** Before scoring, the base ``weights`` vector
               would be blended with the preference deltas — e.g.
               ``adjusted = blend(weights, driver_preferences.weight_deltas, alpha=0.3)``
               — producing a new Weights instance that still sums to 1.0.

            3. **Statelessness preserved:** The preference data is passed *into* the
               call (read-only); the Orchestrator itself never reads from or writes
               to Memory. Per-request processing remains stateless (R11). Memory
               retrieval and persistence would be handled by an outer layer (e.g.
               the agent framework or a pre/post hook) so that the Orchestrator
               remains a pure function of its inputs.

            This is additive — it does not change the per-request processing model,
            only enriches the weight vector before scoring begins.
        """
        # --- Active route shaping for scenic/fun intents ---
        if intent_kind in ("scenic", "fun"):
            result = await self._active_route_shaping(
                origin=origin,
                dest=dest,
                weights=weights,
                intent_kind=intent_kind,
                max_detour=max_detour,
                elevation_data=elevation_data,
                sample_results_fn=sample_results_fn,
                stopovers=stopovers,
            )
            if result is not None:
                return result
            # If active shaping failed, fall through to standard generation

        # --- Standard generation pass (for blend or fallback) ---
        gen_result = await self.generation_pass(
            origin=origin,
            dest=dest,
            weights=weights,
            elevation_data=elevation_data,
            sample_results_fn=sample_results_fn,
            intent_kind=intent_kind,
            stopovers=stopovers,
        )

        # If generation failed, return the error immediately
        if isinstance(gen_result, dict):
            return gen_result

        # gen_result is the best ScoredCandidate from generation
        initial_best: ScoredCandidate = gen_result

        # If already above threshold, no reshaping needed (R4.4 early exit)
        if initial_best.scores["total"] >= self._score_threshold:
            return initial_best

        # --- Reshaping loop ---
        best = await self.reshape_loop(
            origin=origin,
            dest=dest,
            weights=weights,
            initial_best=initial_best,
            scored_candidates=[initial_best],
            intent_kind=intent_kind,
            stopovers=stopovers,
        )

        return best

    async def _active_route_shaping(
        self,
        origin: str,
        dest: str,
        weights: Weights,
        intent_kind: str,
        max_detour: float,
        elevation_data: list[float] | None = None,
        sample_results_fn: Callable[[Candidate], Awaitable[list[LandUseResult]] | list[LandUseResult] | None] | None = None,
        stopovers: list[str] | None = None,
    ) -> ScoredCandidate | dict[str, Any] | None:
        """Execute active route shaping: discover waypoints, then route through them.

        1. Get a baseline route THROUGH any mandatory stopovers for reference
        2. Discover interesting via-waypoints based on intent
        3. Request the shaped route WITH stopovers + discovered via-waypoints
        4. Also get alternatives (standard generation, through stopovers) for comparison
        5. Score all candidates and return the best

        Mandatory stopovers are merged into every HERE call. The detour budget is
        measured relative to the stopover-respecting baseline, so the extra
        distance the stops themselves add never causes the shaped route to be
        rejected (which would silently drop the driver's stops).

        Returns None if active shaping fails entirely (caller should fall back).
        """
        # Parse coordinates
        origin_parts = origin.split(",")
        dest_parts = dest.split(",")
        origin_coord = (float(origin_parts[0]), float(origin_parts[1]))
        dest_coord = (float(dest_parts[0]), float(dest_parts[1]))

        # --- 1. Get baseline route (through mandatory stopovers) ---
        # The baseline defines the detour budget reference. It must honour the
        # stopovers so their distance is part of the baseline rather than counted
        # as detour against the shaped route.
        baseline_via = _combine_stopovers_with_via(stopovers, None, origin, dest) or None
        try:
            baseline_candidates = await self._here_client.route(
                origin=origin,
                dest=dest,
                via=baseline_via,
                alternatives=0,
            )
        except HereRouteError as exc:
            return {"error": "route_retrieval_failed", "message": str(exc)}

        if not baseline_candidates:
            return {"error": "route_retrieval_failed", "message": "No baseline route returned"}

        baseline = baseline_candidates[0]
        baseline_decoded = decode_into_candidate(baseline)
        fastest_length_m = float(baseline_decoded.summary.length_m)

        logger.info(
            f"Active shaping: baseline route {fastest_length_m/1000:.1f}km, "
            f"intent={intent_kind}, max_detour={max_detour}"
        )

        # --- 2. Discover via-waypoints based on intent ---
        try:
            if intent_kind == "scenic":
                via_points = await discover_scenic_waypoints(
                    origin=origin_coord,
                    dest=dest_coord,
                    here_client=self._here_client,
                    max_detour_factor=max_detour,
                    max_waypoints=3,
                )
            else:  # fun
                via_points = await discover_fun_waypoints(
                    origin=origin_coord,
                    dest=dest_coord,
                    here_client=self._here_client,
                    max_detour_factor=max_detour,
                    max_waypoints=3,
                )
        except Exception as exc:
            logger.warning(f"Waypoint discovery failed: {exc}, falling back to standard generation")
            return None

        if not via_points:
            logger.info("No via-waypoints discovered, falling back to standard generation")
            return None

        logger.info(f"Discovered {len(via_points)} via-waypoints: {via_points}")

        # --- 3. Request shaped route WITH stopovers + discovered via-waypoints ---
        shaped_via = _combine_stopovers_with_via(stopovers, via_points, origin, dest)
        shaped_candidate: ScoredCandidate | None = None
        try:
            shaped_candidates = await self._here_client.route(
                origin=origin,
                dest=dest,
                via=shaped_via,
            )
            if shaped_candidates:
                decoded = decode_into_candidate(shaped_candidates[0])

                # Validate the shaped route is within detour budget
                shaped_length_m = float(decoded.summary.length_m)
                if shaped_length_m <= max_detour * fastest_length_m:
                    # Resolve sample_results for nature scoring
                    sample_results: list[LandUseResult] | None = None
                    if sample_results_fn is not None:
                        result = sample_results_fn(decoded)
                        if hasattr(result, "__await__"):
                            sample_results = await result
                        else:
                            sample_results = result
                    else:
                        # Wire real nature data from HERE Browse API
                        try:
                            sample_results = await self._fetch_nature_samples(decoded)
                        except Exception as exc:
                            logger.warning(f"Nature sampling failed for shaped route: {exc}")
                            sample_results = None

                    # Use candidate's own elevation_data (from 3D polyline)
                    # unless explicitly overridden
                    effective_elevation = elevation_data if elevation_data is not None else decoded.elevation_data

                    shaped_candidate = self._scorer.score(
                        decoded, weights,
                        elevation_data=effective_elevation,
                        sample_results=sample_results,
                        intent_kind=intent_kind,
                    )
                    logger.info(
                        f"Shaped route: {shaped_length_m/1000:.1f}km "
                        f"(+{(shaped_length_m/fastest_length_m - 1)*100:.0f}%), "
                        f"score={shaped_candidate.scores['total']:.3f}"
                    )
                else:
                    logger.info(
                        f"Shaped route too long: {shaped_length_m/1000:.1f}km "
                        f"exceeds budget of {max_detour * fastest_length_m/1000:.1f}km"
                    )
        except HereRouteError as exc:
            logger.warning(f"Shaped route request failed: {exc}")

        # --- 4. Also get alternatives for comparison (also through stopovers) ---
        gen_result = await self.generation_pass(
            origin=origin,
            dest=dest,
            weights=weights,
            elevation_data=elevation_data,
            sample_results_fn=sample_results_fn,
            intent_kind=intent_kind,
            stopovers=stopovers,
        )

        # Determine the best candidate across shaped + alternatives
        if isinstance(gen_result, dict):
            # Generation failed — use shaped candidate if available
            if shaped_candidate is not None:
                return shaped_candidate
            return gen_result

        # Compare shaped candidate vs best alternative
        best = gen_result
        if shaped_candidate is not None:
            if shaped_candidate.scores["total"] > best.scores["total"]:
                best = shaped_candidate
                logger.info("Active shaping produced a better route than alternatives")
            else:
                logger.info("Alternative route scored higher than shaped route")

        return best
