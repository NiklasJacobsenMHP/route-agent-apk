"""
Route Shaping Agent — OpenTelemetry tracing instrumentation.

Emits one structured trace per request containing intent, weight vector,
total candidate count across all passes, per-candidate weighted scores,
and reshaping iteration count.

When a request fails before intent classification, still emits a trace
with determined fields and None/null for absent ones (R10.2).

Requirements: R10.1, R10.2
Design reference: Architecture / AgentCore Runtime, Error Handling
"""

from __future__ import annotations

from typing import Any

from opentelemetry import trace
from opentelemetry.trace import StatusCode

# Module-level tracer instance, scoped to the route-shaping-agent instrumentation.
_tracer = trace.get_tracer("route-shaping-agent", "0.1.0")


class RequestTracer:
    """Wraps OpenTelemetry span creation for a single route-shaping request.

    Usage:
        tracer = RequestTracer()
        tracer.start_trace()
        tracer.set_intent("fun", {"curvature": 0.55, ...})
        tracer.set_candidates(count=8, scores=[0.71, 0.65, ...])
        tracer.set_iterations(1)
        tracer.end_trace(success=True)

    On failure before intent classification (R10.2):
        tracer = RequestTracer()
        tracer.start_trace()
        tracer.end_trace(success=False, error="empty intent")
        # → emits trace with intent=None, weights=None, etc.
    """

    def __init__(self) -> None:
        self._span: trace.Span | None = None
        self._intent_kind: str | None = None
        self._weights: dict[str, float] | None = None
        self._candidate_count: int | None = None
        self._candidate_scores: list[float] | None = None
        self._iteration_count: int | None = None

    def start_trace(self) -> None:
        """Begin a new span for the request."""
        self._span = _tracer.start_span("route_shaping_request")

    def set_intent(self, intent_kind: str, weights: dict[str, float]) -> None:
        """Record the classified intent and weight vector on the span.

        Args:
            intent_kind: One of "scenic", "fun", or "blend".
            weights: The weight vector as a dict with keys
                     {curvature, elevation, nature, street_quality}.
        """
        self._intent_kind = intent_kind
        self._weights = weights

        if self._span is not None:
            self._span.set_attribute("route_shaping.intent", intent_kind)
            self._span.set_attribute(
                "route_shaping.weights.curvature", weights.get("curvature", 0.0)
            )
            self._span.set_attribute(
                "route_shaping.weights.elevation", weights.get("elevation", 0.0)
            )
            self._span.set_attribute(
                "route_shaping.weights.nature", weights.get("nature", 0.0)
            )
            self._span.set_attribute(
                "route_shaping.weights.street_quality",
                weights.get("street_quality", 0.0),
            )

    def set_candidates(self, count: int, scores: list[float]) -> None:
        """Record total candidate count and per-candidate weighted scores.

        Args:
            count: Total number of candidates evaluated across all passes.
            scores: List of weighted scores for each candidate.
        """
        self._candidate_count = count
        self._candidate_scores = scores

        if self._span is not None:
            self._span.set_attribute("route_shaping.candidate_count", count)
            self._span.set_attribute("route_shaping.candidate_scores", scores)

    def set_iterations(self, count: int) -> None:
        """Record the number of reshaping iterations performed.

        Args:
            count: Number of reshaping iterations (0 for single-pass).
        """
        self._iteration_count = count

        if self._span is not None:
            self._span.set_attribute("route_shaping.iterations", count)

    def end_trace(self, success: bool = True, error: str | None = None) -> None:
        """End the span, recording success/failure status.

        When called without prior set_intent/set_candidates/set_iterations,
        the absent fields are recorded as null (R10.2).

        Args:
            success: Whether the request completed successfully.
            error: Optional error description when success is False.
        """
        if self._span is None:
            return

        # R10.2: emit null markers for fields that were never set
        if self._intent_kind is None:
            self._span.set_attribute("route_shaping.intent", "")
            self._span.set_attribute("route_shaping.intent_null", True)
        if self._weights is None:
            self._span.set_attribute("route_shaping.weights_null", True)
        if self._candidate_count is None:
            self._span.set_attribute("route_shaping.candidate_count_null", True)
        if self._candidate_scores is None:
            self._span.set_attribute("route_shaping.candidate_scores_null", True)
        if self._iteration_count is None:
            self._span.set_attribute("route_shaping.iterations_null", True)

        # Set span status
        if success:
            self._span.set_status(StatusCode.OK)
        else:
            self._span.set_status(StatusCode.ERROR, description=error or "unknown error")
            if error:
                self._span.set_attribute("route_shaping.error", error)

        self._span.end()
        self._span = None
