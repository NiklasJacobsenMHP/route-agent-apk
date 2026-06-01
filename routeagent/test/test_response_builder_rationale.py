"""
Unit tests for ResponseBuilder LLM rationale generation.

Validates:
- Mock LLM returns 1 sentence → rationale has 1 sentence.
- Mock LLM returns 5 sentences → rationale truncated to 3 sentences.
- The prompt is conversational and never asks the model to mention scores or any
  unavailable/degraded data, even when axes are degraded.
- Sentence splitting handles `.`, `!`, `?` correctly.

Requirements: R3.3, R3.4, R5.3
"""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import pytest

from config import Weights
from models import Action, Candidate, Intent, RouteSummary, ScoredCandidate
from response_builder import ResponseBuilder, _split_sentences, _truncate_sentences


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SAMPLE_POLYLINE = "BFoz5xJ67i1B1B7PzIhaxL7Y"


def _make_intent(kind: str = "fun") -> Intent:
    """Create a test Intent."""
    weights = Weights(curvature=0.55, elevation=0.45, nature=0.0, street_quality=0.0)
    return Intent(kind=kind, weights=weights, assumed_default=False)


def _make_scored_candidate(
    degraded: list[str] | None = None,
) -> ScoredCandidate:
    """Create a minimal ScoredCandidate for testing."""
    if degraded is None:
        degraded = []

    candidate = Candidate(
        polyline=_SAMPLE_POLYLINE,
        points=[(48.0, 8.0), (48.01, 8.01)],
        summary=RouteSummary(duration_s=840, length_m=12500),
        spans=[],
        actions=[
            Action(action="depart", duration=0, length=0, instruction="Head north"),
        ],
    )

    scores = {
        "curvature": 0.82,
        "elevation": 0.6,
        "nature": 0.5,
        "street_quality": 0.7,
        "total": 0.71,
    }

    return ScoredCandidate(candidate=candidate, scores=scores, degraded=degraded)


def _make_mock_llm(response_text: str):
    """Create a mock LLM callable that returns the given text."""
    captured_prompts: list[str] = []

    async def mock_llm(prompt: str) -> str:
        captured_prompts.append(prompt)
        return response_text

    return mock_llm, captured_prompts


# ---------------------------------------------------------------------------
# Tests: Sentence splitting utility
# ---------------------------------------------------------------------------


class TestSentenceSplitting:
    """Tests for the _split_sentences utility function."""

    def test_split_single_sentence(self):
        """Single sentence ending with period."""
        result = _split_sentences("This is one sentence.")
        assert result == ["This is one sentence."]

    def test_split_multiple_sentences_period(self):
        """Multiple sentences separated by periods."""
        text = "First sentence. Second sentence. Third sentence."
        result = _split_sentences(text)
        assert result == ["First sentence.", "Second sentence.", "Third sentence."]

    def test_split_exclamation_mark(self):
        """Sentence ending with exclamation mark."""
        text = "Great route! It has many curves. Enjoy the drive."
        result = _split_sentences(text)
        assert result == ["Great route!", "It has many curves.", "Enjoy the drive."]

    def test_split_question_mark(self):
        """Sentence ending with question mark."""
        text = "Why this route? It scores highest. The curves are excellent."
        result = _split_sentences(text)
        assert result == ["Why this route?", "It scores highest.", "The curves are excellent."]

    def test_split_empty_string(self):
        """Empty string returns empty list."""
        result = _split_sentences("")
        assert result == []

    def test_split_no_sentence_boundary(self):
        """Text without sentence-ending punctuation treated as single item."""
        result = _split_sentences("No punctuation here")
        assert result == ["No punctuation here"]


class TestTruncateSentences:
    """Tests for the _truncate_sentences utility function."""

    def test_truncate_one_sentence(self):
        """One sentence stays as-is."""
        text = "This route was selected for its curves."
        result = _truncate_sentences(text)
        assert result == "This route was selected for its curves."

    def test_truncate_three_sentences(self):
        """Three sentences stay as-is (at the limit)."""
        text = "First. Second. Third."
        result = _truncate_sentences(text)
        assert result == "First. Second. Third."

    def test_truncate_five_sentences_to_three(self):
        """Five sentences truncated to three."""
        text = "One. Two. Three. Four. Five."
        result = _truncate_sentences(text)
        assert result == "One. Two. Three."

    def test_truncate_empty_string(self):
        """Empty string returns empty string."""
        result = _truncate_sentences("")
        assert result == ""


# ---------------------------------------------------------------------------
# Tests: LLM rationale generation
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
class TestBuildWithRationale:
    """Tests for build_with_rationale() LLM integration."""

    async def test_single_sentence_rationale(self):
        """Mock LLM returns 1 sentence → rationale has 1 sentence."""
        llm_response = "Routed via the ridge road for sustained switchbacks."
        mock_llm, _ = _make_mock_llm(llm_response)

        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["rationale"] == "Routed via the ridge road for sustained switchbacks."

    async def test_five_sentences_truncated_to_three(self):
        """Mock LLM returns 5 sentences → rationale truncated to 3."""
        llm_response = (
            "This route maximizes curves. "
            "The elevation gain is significant. "
            "Nature proximity is moderate. "
            "Street quality is good. "
            "Overall an excellent choice."
        )
        mock_llm, _ = _make_mock_llm(llm_response)

        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert len(sentences) == 3
        assert sentences[0] == "This route maximizes curves."
        assert sentences[1] == "The elevation gain is significant."
        assert sentences[2] == "Nature proximity is moderate."

    async def test_prompt_never_asks_to_mention_degraded_data(self):
        """Even when axes are degraded, the prompt must not instruct the model to
        mention unavailable/missing/estimated data — the rationale stays driver-facing."""
        mock_llm, captured_prompts = _make_mock_llm("I've found you a lovely route.")

        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=["elevation", "nature"])
        intent = _make_intent()

        await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert len(captured_prompts) == 1
        prompt = captured_prompts[0].lower()
        # No instruction to surface degraded/internal details.
        assert "unavailable" in prompt  # only as part of the "do NOT mention ... unavailable" rule
        assert "do not mention" in prompt
        # The prompt does not leak the degraded axis list or scores.
        assert "0.82" not in prompt
        assert "curvature: " not in prompt

    async def test_prompt_is_conversational_and_intent_aware(self):
        """The prompt frames a friendly, driver-facing explanation tied to the intent."""
        mock_llm, captured_prompts = _make_mock_llm("Enjoy the ride!")

        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate(degraded=[])
        intent = _make_intent(kind="scenic")

        await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        prompt = captured_prompts[0]
        assert "driver" in prompt.lower()
        # The friendly description for the scenic intent is woven in.
        assert "scenic and easy on the eyes" in prompt
        # No scores are present in the prompt.
        assert "total" not in prompt.lower()

    async def test_backward_compatible_build_still_works(self):
        """The synchronous build() method still works and sets rationale to empty string."""
        builder = ResponseBuilder()  # No LLM provided
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = builder.build(
            scored=scored,
            intent=intent,
            iterations=0,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        assert result["shaping"]["rationale"] == ""

    async def test_build_with_rationale_raises_without_llm(self):
        """build_with_rationale() raises RuntimeError if no LLM was provided."""
        builder = ResponseBuilder()  # No LLM
        scored = _make_scored_candidate()
        intent = _make_intent()

        with pytest.raises(RuntimeError, match="no LLM callable was provided"):
            await builder.build_with_rationale(
                scored=scored,
                intent=intent,
                iterations=0,
                origin="48.0,8.0",
                dest="48.02,8.02",
            )

    async def test_sentence_splitting_with_exclamation(self):
        """Sentence splitting handles exclamation marks correctly."""
        llm_response = "What a great route! It has amazing curves! The views are stunning! Extra sentence."
        mock_llm, _ = _make_mock_llm(llm_response)

        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert len(sentences) == 3
        assert sentences[0] == "What a great route!"

    async def test_sentence_splitting_with_question_mark(self):
        """Sentence splitting handles question marks correctly."""
        llm_response = "Why this route? It scores highest on curvature. The elevation is also good."
        mock_llm, _ = _make_mock_llm(llm_response)

        builder = ResponseBuilder(llm=mock_llm)
        scored = _make_scored_candidate()
        intent = _make_intent()

        result = await builder.build_with_rationale(
            scored=scored,
            intent=intent,
            iterations=1,
            origin="48.0,8.0",
            dest="48.02,8.02",
        )

        rationale = result["shaping"]["rationale"]
        sentences = _split_sentences(rationale)
        assert len(sentences) == 3
        assert sentences[0] == "Why this route?"
        assert sentences[1] == "It scores highest on curvature."
        assert sentences[2] == "The elevation is also good."
