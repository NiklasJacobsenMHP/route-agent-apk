"""
HERE Autosuggest integration — place autocomplete for the customer frontend.

The browser never holds a HERE API key. Instead the frontend posts an
autosuggest request to the agent's invocation endpoint, and this module performs
the upstream call to the HERE Autosuggest API using the same server-side key that
the routing path uses (injected at call time, never stored here).

Two pieces, kept separate so the parsing is testable without any network:
  - ``normalize_autosuggest`` — pure transform of a raw HERE response into the
    frontend ``PlaceSuggestion`` shape.
  - ``fetch_suggestions`` — async fetch over an injectable HTTP callable, mirroring
    the ``HereClient`` design so tests can supply a fake callable.

Design reference: route-intent-suggestions spec — Autocomplete API Integration (R4).
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable


HERE_AUTOSUGGEST_URL = "https://autosuggest.search.hereapi.com/v1/autosuggest"

# Injectable HTTP callable: async (url, params) -> parsed JSON dict.
AutosuggestCallable = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


def normalize_autosuggest(raw: dict[str, Any], limit: int = 5) -> list[dict[str, Any]]:
    """Transform a raw HERE Autosuggest response into frontend ``PlaceSuggestion`` objects.

    HERE returns a mix of result types; only items that resolve to a concrete
    geographic position (places/addresses) are kept — category and chain query
    suggestions, which carry no ``position``, are dropped. Each kept item is
    reduced to ``{id, title, address, position: {lat, lng}}``.

    Args:
        raw: The parsed HERE Autosuggest JSON (expects an ``items`` list).
        limit: Maximum number of suggestions to return.

    Returns:
        A list of normalized suggestion dicts, capped at *limit* entries.
    """
    if not isinstance(raw, dict):
        return []

    items = raw.get("items")
    if not isinstance(items, list):
        return []

    suggestions: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue

        position = item.get("position")
        if not isinstance(position, dict):
            continue
        lat = position.get("lat")
        lng = position.get("lng")
        if not isinstance(lat, (int, float)) or not isinstance(lng, (int, float)):
            continue

        title = item.get("title") or ""
        address = item.get("address") or {}
        label = address.get("label", "") if isinstance(address, dict) else ""

        suggestions.append(
            {
                "id": str(item.get("id", "")),
                "title": str(title),
                "address": str(label),
                "position": {"lat": float(lat), "lng": float(lng)},
            }
        )

        if len(suggestions) >= limit:
            break

    return suggestions


async def fetch_suggestions(
    query: str,
    at: str | None,
    api_key: str | None,
    http_call: AutosuggestCallable,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Fetch and normalize place suggestions from the HERE Autosuggest API.

    Args:
        query: The partial text the driver has typed.
        at: Geographic bias as a ``"lat,lng"`` string (map center / driver
            location), or None to omit the bias.
        api_key: The HERE API key, injected into the request. May be None in
            local/dev contexts where the upstream call mocks authentication.
        http_call: Async callable performing the GET and returning parsed JSON.
        limit: Maximum number of suggestions to return.

    Returns:
        A list of normalized ``PlaceSuggestion`` dicts (possibly empty).
    """
    params: dict[str, Any] = {"q": query, "limit": limit}
    if at:
        params["at"] = at
    if api_key:
        params["apiKey"] = api_key

    raw = await http_call(HERE_AUTOSUGGEST_URL, params)
    return normalize_autosuggest(raw, limit=limit)
