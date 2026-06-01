"""
Unit tests for IntentParser.

Tests the structured LLM call, JSON parsing, weight sum invariant validation,
correct Intent construction for all intent kinds, empty/whitespace rejection (R1.3),
and ambiguity/assumed_default handling (R1.2).

Requirements: R1.1, R1.2, R1.3
Design reference: Correctness Properties / Property 1
"""

from __future__ import annotations

import sys
import os

# Ensure the src directory is importable when running pytest from the project root.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from intent_parser import IntentParser
from config import Weights
from models import EmptyIntentError, Intent


# ---------------------------------------------------------------------------
# Helpers — mock LLM callables
# ---------------------------------------------------------------------------

def make_llm_mock(response: dict):
    """Create an async LLM callable that returns a fixed response."""
    async def mock_llm(prompt: str) -> dict:
        return response
    return mock_llm


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestIntentParserValidResponse:
    """Tests that valid LLM responses produce correct Intent objects."""

    @pytest.mark.asyncio
    async def test_scenic_intent(self):
        """Mock LLM returns a valid scenic intent → assert kind and weights match."""
        response = {
            "kind": "scenic",
            "weights": {
                "curvature": 0.10,
                "elevation": 0.10,
                "nature": 0.50,
                "street_quality": 0.30,
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("I want a scenic drive through nature")

        assert intent.kind == "scenic"
        assert intent.weights.curvature == 0.10
        assert intent.weights.elevation == 0.10
        assert intent.weights.nature == 0.50
        assert intent.weights.street_quality == 0.30
        assert intent.assumed_default is False

    @pytest.mark.asyncio
    async def test_fun_intent(self):
        """Mock LLM returns a valid fun intent → assert kind and weights match."""
        response = {
            "kind": "fun",
            "weights": {
                "curvature": 0.40,
                "elevation": 0.30,
                "nature": 0.15,
                "street_quality": 0.15,
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("Give me a fun twisty road")

        assert intent.kind == "fun"
        assert intent.weights.curvature == 0.40
        assert intent.weights.elevation == 0.30
        assert intent.weights.nature == 0.15
        assert intent.weights.street_quality == 0.15
        assert intent.assumed_default is False

    @pytest.mark.asyncio
    async def test_blend_intent(self):
        """Mock LLM returns a valid blend intent → assert correct Intent."""
        response = {
            "kind": "blend",
            "weights": {
                "curvature": 0.25,
                "elevation": 0.25,
                "nature": 0.25,
                "street_quality": 0.25,
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("Take me on a nice drive")

        assert intent.kind == "blend"
        assert intent.weights.curvature == 0.25
        assert intent.weights.elevation == 0.25
        assert intent.weights.nature == 0.25
        assert intent.weights.street_quality == 0.25
        assert intent.assumed_default is False


class TestIntentParserWeightSumInvariant:
    """Tests that the weight sum invariant is enforced after every LLM call."""

    @pytest.mark.asyncio
    async def test_weights_not_summing_to_one_raises_value_error(self):
        """Mock LLM returns weights that don't sum to 1.0 → assert ValueError."""
        response = {
            "kind": "fun",
            "weights": {
                "curvature": 0.50,
                "elevation": 0.30,
                "nature": 0.15,
                "street_quality": 0.20,  # sum = 1.15
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))

        with pytest.raises(ValueError, match="must sum to 1.0"):
            await parser.parse("Give me curves")

    @pytest.mark.asyncio
    async def test_weights_summing_to_less_than_one_raises_value_error(self):
        """Mock LLM returns weights summing to less than 1.0 → assert ValueError."""
        response = {
            "kind": "scenic",
            "weights": {
                "curvature": 0.10,
                "elevation": 0.10,
                "nature": 0.30,
                "street_quality": 0.20,  # sum = 0.70
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))

        with pytest.raises(ValueError, match="must sum to 1.0"):
            await parser.parse("Show me nature")

    @pytest.mark.asyncio
    async def test_negative_weight_raises_value_error(self):
        """Mock LLM returns a negative weight component → assert ValueError."""
        response = {
            "kind": "fun",
            "weights": {
                "curvature": 0.60,
                "elevation": 0.50,
                "nature": -0.05,
                "street_quality": -0.05,  # sum = 1.0 but negatives
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))

        with pytest.raises(ValueError):
            await parser.parse("Fast and curvy")

    @pytest.mark.asyncio
    async def test_invalid_kind_raises_value_error(self):
        """Mock LLM returns an invalid kind → assert ValueError."""
        response = {
            "kind": "adventure",
            "weights": {
                "curvature": 0.25,
                "elevation": 0.25,
                "nature": 0.25,
                "street_quality": 0.25,
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))

        with pytest.raises(ValueError, match="Invalid intent kind"):
            await parser.parse("Take me on an adventure")

    @pytest.mark.asyncio
    async def test_weight_sum_checked_after_every_call(self):
        """Verify the invariant is checked on each parse call, not just once."""
        call_count = 0

        async def counting_llm(prompt: str) -> dict:
            nonlocal call_count
            call_count += 1
            # First call valid, second call invalid
            if call_count == 1:
                return {
                    "kind": "blend",
                    "weights": {
                        "curvature": 0.25,
                        "elevation": 0.25,
                        "nature": 0.25,
                        "street_quality": 0.25,
                    },
                }
            else:
                return {
                    "kind": "fun",
                    "weights": {
                        "curvature": 0.50,
                        "elevation": 0.50,
                        "nature": 0.50,
                        "street_quality": 0.50,  # sum = 2.0
                    },
                }

        parser = IntentParser(llm=counting_llm)

        # First call should succeed
        intent = await parser.parse("balanced drive")
        assert intent.kind == "blend"

        # Second call should fail with weight sum violation
        with pytest.raises(ValueError, match="must sum to 1.0"):
            await parser.parse("another request")


# ---------------------------------------------------------------------------
# Tests — Empty/whitespace input rejection (R1.3)
# ---------------------------------------------------------------------------

class TestIntentParserEmptyInput:
    """Tests that empty or whitespace-only input is rejected before any LLM call."""

    @pytest.mark.asyncio
    async def test_empty_string_raises_error(self):
        """Empty string → raises EmptyIntentError immediately, no LLM call."""
        llm_called = False

        async def spy_llm(prompt: str) -> dict:
            nonlocal llm_called
            llm_called = True
            return {"kind": "blend", "weights": {"curvature": 0.25, "elevation": 0.25, "nature": 0.25, "street_quality": 0.25}, "assumed_default": True}

        parser = IntentParser(llm=spy_llm)

        with pytest.raises(EmptyIntentError):
            await parser.parse("")

        assert llm_called is False, "LLM should not be called for empty input"

    @pytest.mark.asyncio
    async def test_whitespace_only_raises_error(self):
        """Whitespace-only string → raises EmptyIntentError immediately, no LLM call."""
        llm_called = False

        async def spy_llm(prompt: str) -> dict:
            nonlocal llm_called
            llm_called = True
            return {"kind": "blend", "weights": {"curvature": 0.25, "elevation": 0.25, "nature": 0.25, "street_quality": 0.25}, "assumed_default": True}

        parser = IntentParser(llm=spy_llm)

        with pytest.raises(EmptyIntentError):
            await parser.parse("   \t\n  ")

        assert llm_called is False, "LLM should not be called for whitespace-only input"

    @pytest.mark.asyncio
    async def test_none_like_empty_raises_error(self):
        """None-like empty string edge case → raises EmptyIntentError."""
        parser = IntentParser(llm=make_llm_mock({}))

        with pytest.raises(EmptyIntentError):
            await parser.parse("")


# ---------------------------------------------------------------------------
# Tests — Ambiguity / assumed_default handling (R1.2)
# ---------------------------------------------------------------------------

class TestIntentParserAssumedDefault:
    """Tests that the ambiguity case (no qualitative vocabulary) is handled correctly."""

    @pytest.mark.asyncio
    async def test_assumed_default_true_forces_blend_weights(self):
        """LLM returns assumed_default=true → Intent has blend weights and assumed_default=True."""
        response = {
            "kind": "blend",
            "weights": {
                "curvature": 0.25,
                "elevation": 0.25,
                "nature": 0.25,
                "street_quality": 0.25,
            },
            "assumed_default": True,
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("take me to the store")

        assert intent.kind == "blend"
        assert intent.weights.curvature == 0.25
        assert intent.weights.elevation == 0.25
        assert intent.weights.nature == 0.25
        assert intent.weights.street_quality == 0.25
        assert intent.assumed_default is True

    @pytest.mark.asyncio
    async def test_assumed_default_true_overrides_non_blend_weights(self):
        """LLM returns assumed_default=true with non-standard weights → forces exact blend weights."""
        # Even if the LLM returns slightly off weights with assumed_default=true,
        # we override to exact blend values.
        response = {
            "kind": "blend",
            "weights": {
                "curvature": 0.30,
                "elevation": 0.20,
                "nature": 0.30,
                "street_quality": 0.20,
            },
            "assumed_default": True,
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("drive me somewhere")

        assert intent.kind == "blend"
        assert intent.weights.curvature == 0.25
        assert intent.weights.elevation == 0.25
        assert intent.weights.nature == 0.25
        assert intent.weights.street_quality == 0.25
        assert intent.assumed_default is True

    @pytest.mark.asyncio
    async def test_assumed_default_false_preserves_llm_weights(self):
        """LLM returns assumed_default=false with valid intent → assumed_default=False, weights preserved."""
        response = {
            "kind": "scenic",
            "weights": {
                "curvature": 0.10,
                "elevation": 0.10,
                "nature": 0.50,
                "street_quality": 0.30,
            },
            "assumed_default": False,
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("I want a scenic drive through nature")

        assert intent.kind == "scenic"
        assert intent.weights.curvature == 0.10
        assert intent.weights.elevation == 0.10
        assert intent.weights.nature == 0.50
        assert intent.weights.street_quality == 0.30
        assert intent.assumed_default is False

    @pytest.mark.asyncio
    async def test_missing_assumed_default_field_defaults_to_false(self):
        """LLM response missing assumed_default field → defaults to False."""
        response = {
            "kind": "fun",
            "weights": {
                "curvature": 0.40,
                "elevation": 0.30,
                "nature": 0.15,
                "street_quality": 0.15,
            },
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("Give me a twisty road")

        assert intent.kind == "fun"
        assert intent.assumed_default is False

    @pytest.mark.asyncio
    async def test_assumed_default_true_forces_kind_to_blend(self):
        """LLM returns assumed_default=true but kind='fun' → kind is forced to 'blend'."""
        response = {
            "kind": "fun",
            "weights": {
                "curvature": 0.40,
                "elevation": 0.30,
                "nature": 0.15,
                "street_quality": 0.15,
            },
            "assumed_default": True,
        }
        parser = IntentParser(llm=make_llm_mock(response))
        intent = await parser.parse("go somewhere")

        assert intent.kind == "blend"
        assert intent.weights.curvature == 0.25
        assert intent.weights.elevation == 0.25
        assert intent.weights.nature == 0.25
        assert intent.weights.street_quality == 0.25
        assert intent.assumed_default is True
