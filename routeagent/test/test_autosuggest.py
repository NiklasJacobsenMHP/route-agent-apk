"""
Unit tests for the HERE Autosuggest integration.

Validates:
  - Raw HERE responses are normalized into the frontend PlaceSuggestion shape
  - Items without a resolvable position are dropped
  - Results are capped at the requested limit
  - fetch_suggestions injects the bias (`at`), key, and limit into the request

Design reference: route-intent-suggestions spec — Autocomplete API Integration (R4).
"""

from __future__ import annotations

import sys
import os

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from autosuggest import (
    HERE_AUTOSUGGEST_URL,
    fetch_suggestions,
    normalize_autosuggest,
)


def _item(title, lat, lng, id_="x", label="Somewhere"):
    return {
        "id": id_,
        "title": title,
        "address": {"label": label},
        "position": {"lat": lat, "lng": lng},
    }


class TestNormalize:
    def test_normalizes_place_items(self):
        raw = {"items": [_item("Munich", 48.137, 11.575, id_="m1", label="Munich, DE")]}
        result = normalize_autosuggest(raw)
        assert result == [
            {
                "id": "m1",
                "title": "Munich",
                "address": "Munich, DE",
                "position": {"lat": 48.137, "lng": 11.575},
            }
        ]

    def test_drops_items_without_position(self):
        raw = {
            "items": [
                {"id": "c1", "title": "Restaurants", "resultType": "categoryQuery"},
                _item("Munich", 48.137, 11.575),
            ]
        }
        result = normalize_autosuggest(raw)
        assert len(result) == 1
        assert result[0]["title"] == "Munich"

    def test_caps_at_limit(self):
        raw = {"items": [_item(f"P{i}", 48.0 + i, 11.0 + i, id_=str(i)) for i in range(10)]}
        result = normalize_autosuggest(raw, limit=5)
        assert len(result) == 5

    def test_missing_address_label_yields_empty_string(self):
        raw = {"items": [{"id": "a", "title": "T", "position": {"lat": 1.0, "lng": 2.0}}]}
        result = normalize_autosuggest(raw)
        assert result[0]["address"] == ""

    @pytest.mark.parametrize("raw", [None, {}, {"items": None}, {"items": "nope"}, "garbage"])
    def test_malformed_responses_return_empty(self, raw):
        assert normalize_autosuggest(raw) == []


class TestFetchSuggestions:
    @pytest.mark.asyncio
    async def test_includes_query_bias_key_and_limit(self):
        captured = {}

        async def fake_http(url, params):
            captured["url"] = url
            captured["params"] = params
            return {"items": [_item("Munich", 48.137, 11.575)]}

        result = await fetch_suggestions(
            query="Mun", at="48.1,11.5", api_key="SECRET", http_call=fake_http, limit=5
        )

        assert captured["url"] == HERE_AUTOSUGGEST_URL
        assert captured["params"]["q"] == "Mun"
        assert captured["params"]["at"] == "48.1,11.5"
        assert captured["params"]["apiKey"] == "SECRET"
        assert captured["params"]["limit"] == 5
        assert len(result) == 1

    @pytest.mark.asyncio
    async def test_omits_bias_and_key_when_absent(self):
        captured = {}

        async def fake_http(url, params):
            captured["params"] = params
            return {"items": []}

        await fetch_suggestions(query="Mun", at=None, api_key=None, http_call=fake_http)

        assert "at" not in captured["params"]
        assert "apiKey" not in captured["params"]
