"""
Smoke tests for Task 0.1 — project scaffold and no-op handler.

Verifies:
- BedrockAgentCoreApp instantiates correctly
- The `invoke` entrypoint is registered and callable
- The no-op handler yields the expected stub response for any prompt
"""

import sys
from pathlib import Path

import pytest

# Add src to path so we can import main directly
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import json  # noqa: E402

import autosuggest  # noqa: E402
import main  # noqa: E402
from main import app, invoke  # noqa: E402


class TestScaffold:
    def test_app_is_initialized(self):
        """BedrockAgentCoreApp must be instantiated at module level."""
        assert app is not None

    def test_invoke_is_registered(self):
        """The invoke function must exist and be callable."""
        assert callable(invoke)
        assert invoke.__name__ == "invoke"


class TestNoOpHandler:
    @pytest.mark.asyncio
    async def test_invoke_echoes_prompt(self):
        """No-op handler must yield a stub response containing the prompt text."""
        payload = {"prompt": "make it scenic"}
        chunks = []
        async for chunk in invoke(payload, context=None):
            chunks.append(chunk)

        assert len(chunks) == 1
        assert "make it scenic" in chunks[0]
        assert "route-agent stub" in chunks[0]

    @pytest.mark.asyncio
    async def test_invoke_handles_empty_prompt(self):
        """No-op handler must not crash on an empty prompt."""
        payload = {"prompt": ""}
        chunks = []
        async for chunk in invoke(payload, context=None):
            chunks.append(chunk)

        assert len(chunks) == 1
        assert "route-agent stub" in chunks[0]

    @pytest.mark.asyncio
    async def test_invoke_handles_missing_prompt_key(self):
        """No-op handler must not crash when the payload has no 'prompt' key."""
        payload = {}
        chunks = []
        async for chunk in invoke(payload, context=None):
            chunks.append(chunk)

        assert len(chunks) == 1
        assert "route-agent stub" in chunks[0]


class TestAutosuggestOp:
    """The `op: autosuggest` branch short-circuits the routing pipeline."""

    @pytest.mark.asyncio
    async def test_empty_query_returns_empty_items_without_network(self):
        payload = {"op": "autosuggest", "q": "   "}
        chunks = [c async for c in invoke(payload, context=None)]
        assert len(chunks) == 1
        assert json.loads(chunks[0]) == {"items": []}

    @pytest.mark.asyncio
    async def test_returns_normalized_suggestions(self, monkeypatch):
        async def fake_key():
            return "SECRET"

        captured = {}

        async def fake_fetch(query, at, api_key, http_call, limit=5):
            captured.update(query=query, at=at, api_key=api_key, limit=limit)
            return [
                {"id": "m1", "title": "Munich", "address": "Munich, DE",
                 "position": {"lat": 48.137, "lng": 11.575}}
            ]

        monkeypatch.setattr(main, "_get_here_api_key", fake_key)
        monkeypatch.setattr(autosuggest, "fetch_suggestions", fake_fetch)

        payload = {"op": "autosuggest", "q": "Mun", "at": "48.1,11.5", "limit": 5}
        chunks = [c async for c in invoke(payload, context=None)]

        assert len(chunks) == 1
        body = json.loads(chunks[0])
        assert body["items"][0]["title"] == "Munich"
        assert captured == {"query": "Mun", "at": "48.1,11.5", "api_key": "SECRET", "limit": 5}

    @pytest.mark.asyncio
    async def test_upstream_failure_yields_empty_items(self, monkeypatch):
        async def fake_key():
            return None

        async def boom(*args, **kwargs):
            raise RuntimeError("HERE down")

        monkeypatch.setattr(main, "_get_here_api_key", fake_key)
        monkeypatch.setattr(autosuggest, "fetch_suggestions", boom)

        payload = {"op": "autosuggest", "q": "Mun"}
        chunks = [c async for c in invoke(payload, context=None)]
        assert json.loads(chunks[0]) == {"items": []}
