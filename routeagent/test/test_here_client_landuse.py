"""
Unit tests for HereClient.landuse()

Validates:
  - Successful call returns LandUseResult with is_available=True and parsed items (R3.4)
  - Timeout returns LandUseResult.unavailable() (is_available=False), does NOT raise (R3.4)
  - HTTP error returns LandUseResult.unavailable(), does NOT raise (R3.4)
  - Correct HERE category IDs are sent in the request
  - The ``at`` parameter is formatted correctly as "lat,lng"
  - The ``in`` parameter encodes the circular search area as "circle:lat,lng;r=meters"
  - Empty items list is handled gracefully

Requirements: R3.4
Design reference: Components and Interfaces / HERE integration (Tier A)
"""

from __future__ import annotations

import asyncio
import sys
import os

import pytest

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from here_client import HereClient
from models import LandUseResult


# ---------------------------------------------------------------------------
# Fixtures / helpers
# ---------------------------------------------------------------------------

LAT = 52.5308
LNG = 13.3847

# Expected HERE category IDs for parks, forest, water (Tier A).
EXPECTED_CATEGORIES = "300-3000-0025,350-3500-0000,080-0000-0000"


def _make_browse_response(items: list[dict] | None = None) -> dict:
    """Build a minimal HERE Browse API response."""
    return {"items": items or []}


def _make_poi_item(distance: int = 120, title: str = "Tiergarten") -> dict:
    """Build a minimal HERE Browse POI item."""
    return {
        "id": "here:pds:place:276u33db-abc123",
        "title": title,
        "distance": distance,
        "position": {"lat": LAT + 0.001, "lng": LNG + 0.001},
        "categories": [{"id": "300-3000-0025", "name": "Park & Recreation Area", "primary": True}],
    }


# ---------------------------------------------------------------------------
# Successful call tests
# ---------------------------------------------------------------------------

class TestLanduseSuccess:
    """Tests for successful HERE Browse API calls."""

    @pytest.mark.asyncio
    async def test_success_returns_land_use_result(self):
        """A successful call returns a LandUseResult instance."""
        async def mock_callable(params: dict) -> dict:
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert isinstance(result, LandUseResult)

    @pytest.mark.asyncio
    async def test_success_is_available_true(self):
        """A successful call sets is_available=True."""
        async def mock_callable(params: dict) -> dict:
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert result.is_available is True

    @pytest.mark.asyncio
    async def test_success_returns_parsed_items(self):
        """A successful call returns the POI items from the HERE response."""
        poi = _make_poi_item(distance=80, title="Stadtpark")

        async def mock_callable(params: dict) -> dict:
            return _make_browse_response(items=[poi])

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert len(result.items) == 1
        assert result.items[0]["title"] == "Stadtpark"
        assert result.items[0]["distance"] == 80

    @pytest.mark.asyncio
    async def test_success_returns_multiple_items(self):
        """A successful call returns all POI items from the HERE response."""
        items = [_make_poi_item(distance=i * 50, title=f"POI {i}") for i in range(5)]

        async def mock_callable(params: dict) -> dict:
            return _make_browse_response(items=items)

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert len(result.items) == 5

    @pytest.mark.asyncio
    async def test_success_empty_items_list(self):
        """A successful call with no nearby POIs returns is_available=True and empty items."""
        async def mock_callable(params: dict) -> dict:
            return _make_browse_response(items=[])

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert result.is_available is True
        assert result.items == []


# ---------------------------------------------------------------------------
# Timeout and error handling tests
# ---------------------------------------------------------------------------

class TestLanduseFailures:
    """Tests for timeout and error handling — must return sentinel, never raise."""

    @pytest.mark.asyncio
    async def test_timeout_returns_unavailable_sentinel(self):
        """A timeout returns LandUseResult.unavailable() and does NOT raise."""
        async def mock_callable(params: dict) -> dict:
            await asyncio.sleep(60)  # will be cancelled by wait_for
            return _make_browse_response()

        # Use a very short timeout so the test runs quickly.
        client = HereClient(landuse_callable=mock_callable, landuse_timeout_s=1)
        result = await client.landuse(LAT, LNG)

        assert isinstance(result, LandUseResult)
        assert result.is_available is False
        assert result.items == []

    @pytest.mark.asyncio
    async def test_timeout_does_not_raise(self):
        """A timeout must not propagate an exception to the caller."""
        async def mock_callable(params: dict) -> dict:
            await asyncio.sleep(60)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable, landuse_timeout_s=1)

        # Should complete without raising
        try:
            await client.landuse(LAT, LNG)
        except Exception as exc:
            pytest.fail(f"landuse() raised unexpectedly on timeout: {exc!r}")

    @pytest.mark.asyncio
    async def test_http_error_returns_unavailable_sentinel(self):
        """An HTTP error returns LandUseResult.unavailable() and does NOT raise."""
        async def mock_callable(params: dict) -> dict:
            raise RuntimeError("HTTP 503 Service Unavailable")

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert isinstance(result, LandUseResult)
        assert result.is_available is False
        assert result.items == []

    @pytest.mark.asyncio
    async def test_http_error_does_not_raise(self):
        """An HTTP error must not propagate an exception to the caller."""
        async def mock_callable(params: dict) -> dict:
            raise ConnectionError("Network unreachable")

        client = HereClient(landuse_callable=mock_callable)

        try:
            await client.landuse(LAT, LNG)
        except Exception as exc:
            pytest.fail(f"landuse() raised unexpectedly on HTTP error: {exc!r}")

    @pytest.mark.asyncio
    async def test_generic_exception_returns_unavailable_sentinel(self):
        """Any unexpected exception returns the sentinel and does NOT raise."""
        async def mock_callable(params: dict) -> dict:
            raise ValueError("Unexpected parse error")

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        assert result.is_available is False

    @pytest.mark.asyncio
    async def test_unavailable_sentinel_matches_class_method(self):
        """The sentinel returned on failure equals LandUseResult.unavailable()."""
        async def mock_callable(params: dict) -> dict:
            raise RuntimeError("fail")

        client = HereClient(landuse_callable=mock_callable)
        result = await client.landuse(LAT, LNG)

        expected = LandUseResult.unavailable()
        assert result.is_available == expected.is_available
        assert result.items == expected.items


# ---------------------------------------------------------------------------
# Request parameter tests
# ---------------------------------------------------------------------------

class TestLanduseRequestParams:
    """Tests that the correct parameters are sent to the HERE Browse API."""

    @pytest.mark.asyncio
    async def test_at_param_formatted_as_lat_lng(self):
        """The ``at`` parameter must be formatted as 'lat,lng'."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        assert captured_params.get("at") == f"{LAT},{LNG}"

    @pytest.mark.asyncio
    async def test_at_param_uses_provided_coordinates(self):
        """The ``at`` parameter reflects the exact lat/lng passed to landuse()."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        test_lat, test_lng = 48.8566, 2.3522  # Paris
        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(test_lat, test_lng)

        assert captured_params.get("at") == f"{test_lat},{test_lng}"

    @pytest.mark.asyncio
    async def test_categories_include_parks(self):
        """The request must include the HERE category ID for parks (300-3000-0025)."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        categories = captured_params.get("categories", "")
        assert "300-3000-0025" in categories

    @pytest.mark.asyncio
    async def test_categories_include_forest(self):
        """The request must include the HERE category ID for forest (350-3500-0000)."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        categories = captured_params.get("categories", "")
        assert "350-3500-0000" in categories

    @pytest.mark.asyncio
    async def test_categories_include_water(self):
        """The request must include the HERE category ID for water (080-0000-0000)."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        categories = captured_params.get("categories", "")
        assert "080-0000-0000" in categories

    @pytest.mark.asyncio
    async def test_categories_match_expected_set(self):
        """The categories parameter must contain exactly the three nature category IDs."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        assert captured_params.get("categories") == EXPECTED_CATEGORIES

    @pytest.mark.asyncio
    async def test_uses_in_circle_area_filter_not_invalid_circle_param(self):
        """The area filter is sent via ``in=circle:...`` — never a bare ``circle``
        param, which HERE Browse rejects with 400 (regression guard)."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        assert "circle" not in captured_params
        assert captured_params.get("in", "").startswith(f"circle:{LAT},{LNG};r=")

    @pytest.mark.asyncio
    async def test_default_radius_is_2000m(self):
        """The default search radius is 2000 metres (matches the scorer's
        nature-proximity normalization radius)."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG)

        assert "r=2000" in captured_params.get("in", "")

    @pytest.mark.asyncio
    async def test_custom_radius_is_sent(self):
        """A custom radius_m is reflected in the ``in`` parameter."""
        captured_params: dict = {}

        async def mock_callable(params: dict) -> dict:
            captured_params.update(params)
            return _make_browse_response()

        client = HereClient(landuse_callable=mock_callable)
        await client.landuse(LAT, LNG, radius_m=1000)

        assert "r=1000" in captured_params.get("in", "")


# ---------------------------------------------------------------------------
# LandUseResult model tests
# ---------------------------------------------------------------------------

class TestLandUseResultModel:
    """Tests for the LandUseResult dataclass and its class methods."""

    def test_unavailable_returns_land_use_result(self):
        """LandUseResult.unavailable() returns a LandUseResult instance."""
        result = LandUseResult.unavailable()
        assert isinstance(result, LandUseResult)

    def test_unavailable_is_available_false(self):
        """LandUseResult.unavailable() has is_available=False."""
        result = LandUseResult.unavailable()
        assert result.is_available is False

    def test_unavailable_items_empty(self):
        """LandUseResult.unavailable() has an empty items list."""
        result = LandUseResult.unavailable()
        assert result.items == []

    def test_available_result_construction(self):
        """LandUseResult can be constructed with items and is_available=True."""
        items = [{"id": "abc", "distance": 100}]
        result = LandUseResult(items=items, is_available=True)
        assert result.is_available is True
        assert result.items == items

    def test_unavailable_items_list_is_independent(self):
        """Each call to unavailable() returns a fresh list (no shared state)."""
        r1 = LandUseResult.unavailable()
        r2 = LandUseResult.unavailable()
        r1.items.append({"id": "x"})
        assert r2.items == []
