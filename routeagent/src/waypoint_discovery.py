"""
Route Shaping Agent — Active Waypoint Discovery.

Proactively discovers interesting via-waypoints along the origin→destination
corridor BEFORE requesting the route from HERE. This makes scenic and fun
routes genuinely different by forcing the route through interesting areas.

Key difference between scenic and fun:
- Scenic: searches for parks, lakes, forests, scenic viewpoints — nature POIs
- Fun: searches for mountainous terrain, picks points offset from the highway
  corridor to force winding roads through hills

Requirements: Active route shaping for scenic/fun intents
"""

from __future__ import annotations

import asyncio
import logging
import math
from typing import Any

from config import HERE_LANDUSE_TIMEOUT_S
from here_client import HereClient
from scorer import _haversine_m

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# HERE Browse category IDs for scenic waypoints
# Scenic cares about: famous landmarks, green areas, viewpoints, waterways
_SCENIC_CATEGORIES = [
    "300-3000-0025",   # Park & Recreation Area
    "300-3000-0000",   # Leisure & Outdoor
    "350-3500-0000",   # Natural & Geographical Feature
    "110-1100-0000",   # Lake, River, Waterfall
    "300-3200-0000",   # Tourist Attraction / Landmark
    "300-3000-0023",   # Scenic/Panoramic View
    "300-3100-0000",   # Monument / Memorial
    "550-5510-0000",   # Museum
    "800-8000-0000",   # Historical Monument / Building
]

# HERE Browse category IDs for fun/driving waypoints
# Fun cares about: mountain passes, hilly terrain, winding roads
# We use geographic features to find elevation changes
_FUN_CATEGORIES = [
    "350-3500-0000",   # Natural & Geographical Feature (mountains, hills)
    "350-3510-0000",   # Mountain / Hill
    "350-3520-0000",   # Mountain Pass
    "350-3550-0000",   # Valley
]

# Earth radius in km for offset calculations
_EARTH_RADIUS_KM = 6371.0


# ---------------------------------------------------------------------------
# Geometry helpers
# ---------------------------------------------------------------------------


def _straight_line_distance_km(
    origin: tuple[float, float],
    dest: tuple[float, float],
) -> float:
    """Compute straight-line distance between two points in km."""
    return _haversine_m(origin, dest) / 1000.0


def _bearing_rad(
    origin: tuple[float, float],
    dest: tuple[float, float],
) -> float:
    """Compute bearing from origin to dest in radians."""
    lat1 = math.radians(origin[0])
    lat2 = math.radians(dest[0])
    dlng = math.radians(dest[1] - origin[1])

    x = math.sin(dlng) * math.cos(lat2)
    y = (math.cos(lat1) * math.sin(lat2) -
         math.sin(lat1) * math.cos(lat2) * math.cos(dlng))

    return math.atan2(x, y)


def _offset_point(
    point: tuple[float, float],
    bearing_rad: float,
    distance_km: float,
) -> tuple[float, float]:
    """Compute a new point at a given bearing and distance from a start point.

    Uses the spherical law of cosines for short distances.
    """
    lat1 = math.radians(point[0])
    lng1 = math.radians(point[1])
    d = distance_km / _EARTH_RADIUS_KM

    lat2 = math.asin(
        math.sin(lat1) * math.cos(d) +
        math.cos(lat1) * math.sin(d) * math.cos(bearing_rad)
    )
    lng2 = lng1 + math.atan2(
        math.sin(bearing_rad) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2)
    )

    return (math.degrees(lat2), math.degrees(lng2))


def _sample_corridor_points(
    origin: tuple[float, float],
    dest: tuple[float, float],
    n_samples: int = 5,
    perpendicular_offset_km: float = 15.0,
) -> list[tuple[float, float]]:
    """
    Generate sample points along and offset from the O→D corridor.

    For each of n_samples evenly spaced along the line:
    - Compute the point on the line
    - Offset it perpendicular to the line direction by perpendicular_offset_km
    - This creates a "search corridor" wider than the direct path

    Returns points offset to one side (alternating left/right for variety).
    """
    if n_samples <= 0:
        return []

    route_bearing = _bearing_rad(origin, dest)
    # Perpendicular bearings (left and right of the route direction)
    perp_left = route_bearing - math.pi / 2
    perp_right = route_bearing + math.pi / 2

    samples: list[tuple[float, float]] = []

    for i in range(n_samples):
        # Fraction along the route (skip endpoints, sample interior)
        frac = (i + 1) / (n_samples + 1)

        # Interpolate point along the straight line
        lat = origin[0] + frac * (dest[0] - origin[0])
        lng = origin[1] + frac * (dest[1] - origin[1])
        line_point = (lat, lng)

        # Alternate offset direction for variety
        if i % 2 == 0:
            offset_bearing = perp_left
        else:
            offset_bearing = perp_right

        # Apply perpendicular offset
        offset_point = _offset_point(line_point, offset_bearing, perpendicular_offset_km)
        samples.append(offset_point)

    return samples


def _compute_search_params(
    origin: tuple[float, float],
    dest: tuple[float, float],
    max_detour_factor: float,
    intent: str,
) -> tuple[int, float]:
    """Compute n_samples and perpendicular_offset_km based on route length and intent.

    For short routes (< 50km): fewer samples, smaller offsets
    For long routes (> 200km): more samples, larger offsets
    The offset is proportional to (max_detour_factor - 1.0)

    Returns:
        (n_samples, perpendicular_offset_km)
    """
    distance_km = _straight_line_distance_km(origin, dest)
    detour_allowance = max_detour_factor - 1.0  # e.g. 0.4 for 1.4

    if distance_km < 50:
        base_samples = 2
        base_offset_km = 5.0
    elif distance_km < 200:
        base_samples = 3
        base_offset_km = 15.0
    else:
        base_samples = 4
        base_offset_km = 25.0

    # Scale offset by detour allowance (larger budget = wider search)
    offset_km = base_offset_km * (detour_allowance / 0.4)

    # Fun intent uses larger offsets to force non-highway terrain
    if intent == "fun":
        offset_km *= 2.0

    # Clamp offset to reasonable bounds
    offset_km = max(3.0, min(offset_km, distance_km * 0.3))

    return base_samples, offset_km


# ---------------------------------------------------------------------------
# HERE Browse API query helper
# ---------------------------------------------------------------------------


async def _browse_pois_at_point(
    here_client: HereClient,
    lat: float,
    lng: float,
    categories: list[str],
    radius_m: int = 5000,
) -> list[dict[str, Any]]:
    """Query HERE Browse API for POIs near a point.

    Returns a list of POI items with at minimum 'position' and 'distance' fields.
    Returns empty list on timeout or error.
    """
    try:
        categories_str = ",".join(categories)
        result = await here_client.landuse(lat, lng, radius_m=radius_m, categories=categories_str)
        if result.is_available and result.items:
            return result.items
    except Exception as exc:
        logger.debug(f"Browse API query failed at ({lat},{lng}): {exc}")

    return []


# ---------------------------------------------------------------------------
# Waypoint validation
# ---------------------------------------------------------------------------


def _validate_waypoints_within_budget(
    origin: tuple[float, float],
    dest: tuple[float, float],
    waypoints: list[tuple[float, float]],
    max_detour_factor: float,
) -> list[tuple[float, float]]:
    """Filter waypoints to ensure routing through them stays within detour budget.

    Uses a simple heuristic: the sum of straight-line distances
    origin→wp1→wp2→...→dest must be <= max_detour_factor * straight_line_distance.

    This is conservative (actual road distance will be longer), but prevents
    obviously excessive detours.
    """
    straight_distance = _haversine_m(origin, dest)
    if straight_distance <= 0:
        return []

    max_allowed = max_detour_factor * straight_distance
    valid: list[tuple[float, float]] = []

    for wp in waypoints:
        # Check if adding this waypoint keeps us within budget
        test_points = [origin] + valid + [wp, dest]
        total_distance = sum(
            _haversine_m(test_points[i], test_points[i + 1])
            for i in range(len(test_points) - 1)
        )
        if total_distance <= max_allowed:
            valid.append(wp)

    return valid


# ---------------------------------------------------------------------------
# Public API — Scenic waypoint discovery
# ---------------------------------------------------------------------------


async def discover_scenic_waypoints(
    origin: tuple[float, float],
    dest: tuple[float, float],
    here_client: HereClient,
    max_detour_factor: float = 1.4,
    max_waypoints: int = 3,
) -> list[str]:
    """
    Find scenic waypoints (parks, lakes, forests, viewpoints) along the corridor.

    Algorithm:
    1. Compute sample points along the corridor based on route length
    2. At each sample point, offset perpendicular to the route direction
    3. Query HERE Browse API at each sample point for nature POIs
    4. Select the best POIs (closest to the corridor, most interesting)
    5. Return them as "lat,lng" via-point strings
    6. Validate that routing through them stays within the detour budget

    Args:
        origin: (lat, lng) tuple for the origin
        dest: (lat, lng) tuple for the destination
        here_client: HereClient instance for API calls
        max_detour_factor: Maximum allowed route distance as multiplier of fastest
        max_waypoints: Maximum number of via-waypoints to return

    Returns:
        List of "lat,lng" strings suitable for HERE API via parameter
    """
    n_samples, offset_km = _compute_search_params(
        origin, dest, max_detour_factor, "scenic"
    )

    # Generate corridor sample points
    sample_points = _sample_corridor_points(
        origin, dest,
        n_samples=n_samples,
        perpendicular_offset_km=offset_km,
    )

    if not sample_points:
        return []

    # Query HERE Browse API at each sample point for nature POIs
    # Use asyncio.gather for parallel queries with a timeout
    poi_results: list[list[dict]] = []
    try:
        tasks = [
            _browse_pois_at_point(
                here_client, pt[0], pt[1],
                categories=_SCENIC_CATEGORIES,
                radius_m=5000,
            )
            for pt in sample_points
        ]
        poi_results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True),
            timeout=HERE_LANDUSE_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        logger.warning("Scenic POI discovery timed out, falling back to geometric points")
        # Fall back to geometric offset points (no POI data needed)
        waypoint_coords = sample_points[:max_waypoints]
        waypoint_coords = _validate_waypoints_within_budget(
            origin, dest, waypoint_coords, max_detour_factor
        )
        return [f"{lat},{lng}" for lat, lng in waypoint_coords]

    # Collect discovered POI locations, preferring those with actual POIs
    discovered_waypoints: list[tuple[float, float, float]] = []  # (lat, lng, score)

    for i, result in enumerate(poi_results):
        if isinstance(result, Exception) or not result:
            # No POIs found at this sample point — use the geometric point
            # with a lower priority score
            pt = sample_points[i]
            discovered_waypoints.append((pt[0], pt[1], 0.3))
        else:
            # POIs found — use the closest POI's position
            # Score based on number of POIs (more = more scenic area)
            best_poi = None
            min_distance = float("inf")
            for poi in result:
                dist = poi.get("distance", float("inf"))
                if dist < min_distance:
                    min_distance = dist
                    best_poi = poi

            if best_poi and "position" in best_poi:
                pos = best_poi["position"]
                lat = pos.get("lat", sample_points[i][0])
                lng = pos.get("lng", sample_points[i][1])
                # Score: more POIs nearby = better scenic value
                score = min(1.0, len(result) / 5.0)
                discovered_waypoints.append((lat, lng, score))
            else:
                pt = sample_points[i]
                discovered_waypoints.append((pt[0], pt[1], 0.5))

    # Sort by score descending (best scenic areas first)
    discovered_waypoints.sort(key=lambda x: x[2], reverse=True)

    # Take top candidates and validate within budget
    candidate_coords = [(lat, lng) for lat, lng, _ in discovered_waypoints[:max_waypoints + 2]]
    valid_coords = _validate_waypoints_within_budget(
        origin, dest, candidate_coords, max_detour_factor
    )

    # Limit to max_waypoints
    valid_coords = valid_coords[:max_waypoints]

    return [f"{lat},{lng}" for lat, lng in valid_coords]


# ---------------------------------------------------------------------------
# Public API — Fun waypoint discovery
# ---------------------------------------------------------------------------


async def discover_fun_waypoints(
    origin: tuple[float, float],
    dest: tuple[float, float],
    here_client: HereClient,
    max_detour_factor: float = 1.4,
    max_waypoints: int = 3,
) -> list[str]:
    """
    Find fun/curvy waypoints (mountain passes, hilly areas, winding roads).

    Algorithm:
    1. Compute sample points along the corridor with larger offsets
    2. Offset perpendicular to find areas AWAY from the direct highway corridor
    3. Query HERE Browse API for mountain/hill features
    4. For "fun", prefer points at higher elevation or in mountainous areas
    5. Use larger offsets to force the route through non-highway terrain
    6. The HERE routing with these via-points will naturally find winding roads

    Args:
        origin: (lat, lng) tuple for the origin
        dest: (lat, lng) tuple for the destination
        here_client: HereClient instance for API calls
        max_detour_factor: Maximum allowed route distance as multiplier of fastest
        max_waypoints: Maximum number of via-waypoints to return

    Returns:
        List of "lat,lng" strings suitable for HERE API via parameter
    """
    n_samples, offset_km = _compute_search_params(
        origin, dest, max_detour_factor, "fun"
    )

    # Generate corridor sample points with larger offsets for fun routes
    sample_points = _sample_corridor_points(
        origin, dest,
        n_samples=n_samples,
        perpendicular_offset_km=offset_km,
    )

    if not sample_points:
        return []

    # Query HERE Browse API for mountain/geographical features
    poi_results: list[list[dict]] = []
    try:
        tasks = [
            _browse_pois_at_point(
                here_client, pt[0], pt[1],
                categories=_FUN_CATEGORIES,
                radius_m=8000,  # Larger radius for fun — looking for terrain features
            )
            for pt in sample_points
        ]
        poi_results = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True),
            timeout=HERE_LANDUSE_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        logger.warning("Fun POI discovery timed out, falling back to geometric points")
        # For fun routes, geometric offset points are actually useful —
        # they force the route away from the direct highway corridor
        waypoint_coords = sample_points[:max_waypoints]
        waypoint_coords = _validate_waypoints_within_budget(
            origin, dest, waypoint_coords, max_detour_factor
        )
        return [f"{lat},{lng}" for lat, lng in waypoint_coords]

    # For fun routes, we PREFER the geometric offset points even without POIs,
    # because being away from the highway corridor naturally produces curvy routes.
    # POIs (mountains, hills) are a bonus that confirms the area is interesting.
    discovered_waypoints: list[tuple[float, float, float]] = []

    for i, result in enumerate(poi_results):
        pt = sample_points[i]
        if isinstance(result, Exception) or not result:
            # No mountain POIs — still use the offset point (forces non-highway)
            # Give it a moderate score since offset alone creates curves
            discovered_waypoints.append((pt[0], pt[1], 0.5))
        else:
            # Mountain/hill POIs found — this is a great fun waypoint
            best_poi = None
            min_distance = float("inf")
            for poi in result:
                dist = poi.get("distance", float("inf"))
                if dist < min_distance:
                    min_distance = dist
                    best_poi = poi

            if best_poi and "position" in best_poi:
                pos = best_poi["position"]
                lat = pos.get("lat", pt[0])
                lng = pos.get("lng", pt[1])
                # Higher score for mountain/hill features
                score = min(1.0, 0.6 + len(result) / 10.0)
                discovered_waypoints.append((lat, lng, score))
            else:
                discovered_waypoints.append((pt[0], pt[1], 0.5))

    # Sort by score descending
    discovered_waypoints.sort(key=lambda x: x[2], reverse=True)

    # Take top candidates and validate within budget
    candidate_coords = [(lat, lng) for lat, lng, _ in discovered_waypoints[:max_waypoints + 2]]
    valid_coords = _validate_waypoints_within_budget(
        origin, dest, candidate_coords, max_detour_factor
    )

    # Limit to max_waypoints
    valid_coords = valid_coords[:max_waypoints]

    return [f"{lat},{lng}" for lat, lng in valid_coords]
