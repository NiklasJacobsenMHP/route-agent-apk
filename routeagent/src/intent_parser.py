"""
Route Shaping Agent — Intent Parser.

Uses a structured LLM call (constrained JSON output) to classify free-text
driving intent into an Intent object with a weight vector.

Requirements: R1.1, R1.2, R1.3
Design reference: Correctness Properties / Property 1
"""

from __future__ import annotations

import json
from typing import Any, Callable, Awaitable

from config import Weights, WEIGHT_PRESETS
from models import EmptyIntentError, Intent


# Type alias for the injectable LLM callable.
# Accepts a prompt string and returns a parsed dict (the JSON response).
LLMCallable = Callable[[str], Awaitable[dict[str, Any]]]

# The structured prompt sent to the LLM for intent classification.
INTENT_PROMPT_TEMPLATE = """\
You are a route intent classifier. Given a user's free-text driving request, \
classify it into exactly one intent and produce a weight vector.

Respond with ONLY a JSON object (no markdown, no explanation) with this exact schema:
{{
  "kind": "<one of: scenic, fun, blend, comfort>",
  "weights": {{
    "curvature": <float>,
    "elevation": <float>,
    "nature": <float>,
    "street_quality": <float>
  }},
  "assumed_default": <boolean>
}}

Rules:
- "kind" must be exactly one of: "scenic", "fun", "blend", or "comfort"
- All weight values must be >= 0.0 and <= 1.0
- The four weight values MUST sum to exactly 1.0
- "scenic" intent emphasizes nature and street_quality (parks, views, green roads)
- "fun" intent emphasizes curvature and elevation (curves, hills, mountain passes)
- "comfort" intent emphasizes street_quality very heavily and minimizes curvature \
and elevation (smooth highways, no turns, no bumps — ideal for sleeping passengers, \
long relaxed drives, or when the driver wants the smoothest possible ride)
- "blend" intent balances all four equally
- Set "assumed_default" to true ONLY when the user's text contains no words or \
phrases associated with any driving preference. In that case, set kind to "blend" \
and weights to all 0.25.
- Set "assumed_default" to false when the user's text clearly expresses a preference.
- For "comfort": set weights to approximately curvature=0.05, elevation=0.05, \
nature=0.10, street_quality=0.80

User request: {text}
"""


class IntentParser:
    """
    Parses free-text driving intent into a structured Intent object.

    Uses an injectable LLM callable for testability. The callable signature is:
        async (prompt: str) -> dict
    returning the parsed JSON response from the model.

    Requirements: R1.1, R1.2, R1.3
    Design reference: Components and Interfaces / IntentParser
    """

    def __init__(self, llm: LLMCallable) -> None:
        """
        Initialize the IntentParser with an LLM callable.

        Args:
            llm: An async callable that accepts a prompt string and returns
                 a dict representing the parsed JSON response.
        """
        self._llm = llm

    async def parse(self, text: str) -> Intent:
        """
        Classify free-text input into an Intent with a validated weight vector.

        Args:
            text: The user's free-text driving request.

        Returns:
            An Intent object with kind, weights, and assumed_default flag.

        Raises:
            EmptyIntentError: If the input text is empty or whitespace-only (R1.3).
                              Raised before any LLM call is made.
            ValueError: If the LLM response weights do not sum to 1.0
                        (within floating-point tolerance of 1e-9).
            ValueError: If the LLM response contains an invalid kind value.
            KeyError: If the LLM response is missing required fields.
        """
        # R1.3: Reject empty/whitespace input immediately, before any LLM call.
        if not text or not text.strip():
            raise EmptyIntentError()

        prompt = INTENT_PROMPT_TEMPLATE.format(text=text)
        response = await self._llm(prompt)

        # Extract and validate kind
        kind = response["kind"]
        if kind not in ("scenic", "fun", "blend", "comfort"):
            raise ValueError(
                f"Invalid intent kind '{kind}'; must be one of: scenic, fun, blend, comfort"
            )

        # R1.2: Check if the LLM signalled no qualitative vocabulary detected.
        assumed_default = bool(response.get("assumed_default", False))

        # When assumed_default is true, force exact blend weights (R1.2).
        if assumed_default:
            kind = "blend"
            weights = WEIGHT_PRESETS["blend"]
            return Intent(kind=kind, weights=weights, assumed_default=True)

        # Extract weight components
        weights_data = response["weights"]
        curvature = float(weights_data["curvature"])
        elevation = float(weights_data["elevation"])
        nature = float(weights_data["nature"])
        street_quality = float(weights_data["street_quality"])

        # Validate the weight sum invariant (Property 1)
        total = curvature + elevation + nature + street_quality
        if abs(total - 1.0) > 1e-9:
            raise ValueError(
                f"Weight components must sum to 1.0, got {total}"
            )

        # Construct the Weights object (its __post_init__ also validates)
        weights = Weights(
            curvature=curvature,
            elevation=elevation,
            nature=nature,
            street_quality=street_quality,
        )

        return Intent(kind=kind, weights=weights, assumed_default=False)
