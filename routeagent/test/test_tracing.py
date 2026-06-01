"""
Unit tests for routeagent.src.tracing

Validates:
  - RequestTracer creates a span with the correct attributes on success
  - Partial trace (failure before intent) still emits with null fields (R10.2)
  - All expected attributes are set on successful completion (R10.1)
  - Span status is set correctly for success and failure cases

Requirements: R10.1, R10.2
"""

import sys
import os
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


class TestRequestTracerSuccess:
    """Tests for a fully successful trace (R10.1)."""

    def test_start_trace_creates_span(self):
        """start_trace() should create a span via the tracer."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer

            tracer = RequestTracer()
            tracer.start_trace()

            mock_tracer.start_span.assert_called_once_with("route_shaping_request")

    def test_set_intent_records_attributes(self):
        """set_intent() should set intent and weight attributes on the span."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.set_intent(
                "fun",
                {
                    "curvature": 0.55,
                    "elevation": 0.45,
                    "nature": 0.0,
                    "street_quality": 0.0,
                },
            )

            mock_span.set_attribute.assert_any_call("route_shaping.intent", "fun")
            mock_span.set_attribute.assert_any_call(
                "route_shaping.weights.curvature", 0.55
            )
            mock_span.set_attribute.assert_any_call(
                "route_shaping.weights.elevation", 0.45
            )
            mock_span.set_attribute.assert_any_call(
                "route_shaping.weights.nature", 0.0
            )
            mock_span.set_attribute.assert_any_call(
                "route_shaping.weights.street_quality", 0.0
            )

    def test_set_candidates_records_count_and_scores(self):
        """set_candidates() should set candidate count and scores on the span."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.set_candidates(count=8, scores=[0.71, 0.65, 0.58, 0.52, 0.49, 0.45, 0.72, 0.68])

            mock_span.set_attribute.assert_any_call("route_shaping.candidate_count", 8)
            mock_span.set_attribute.assert_any_call(
                "route_shaping.candidate_scores",
                [0.71, 0.65, 0.58, 0.52, 0.49, 0.45, 0.72, 0.68],
            )

    def test_set_iterations_records_count(self):
        """set_iterations() should set the iteration count on the span."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.set_iterations(2)

            mock_span.set_attribute.assert_any_call("route_shaping.iterations", 2)

    def test_end_trace_success_sets_ok_status(self):
        """end_trace(success=True) should set span status to OK and end the span."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer
            from opentelemetry.trace import StatusCode

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.set_intent(
                "scenic",
                {
                    "curvature": 0.10,
                    "elevation": 0.10,
                    "nature": 0.50,
                    "street_quality": 0.30,
                },
            )
            tracer.set_candidates(count=6, scores=[0.6, 0.55, 0.5, 0.48, 0.45, 0.42])
            tracer.set_iterations(1)
            tracer.end_trace(success=True)

            mock_span.set_status.assert_called_once_with(StatusCode.OK)
            mock_span.end.assert_called_once()

    def test_full_trace_sets_all_attributes(self):
        """A complete trace should set all expected attributes without null markers."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.set_intent(
                "blend",
                {
                    "curvature": 0.25,
                    "elevation": 0.25,
                    "nature": 0.25,
                    "street_quality": 0.25,
                },
            )
            tracer.set_candidates(count=6, scores=[0.5, 0.6, 0.55, 0.48, 0.52, 0.61])
            tracer.set_iterations(0)
            tracer.end_trace(success=True)

            # Collect all set_attribute calls
            attr_calls = {
                call[0][0]: call[0][1]
                for call in mock_span.set_attribute.call_args_list
            }

            # Verify no null markers are set for a complete trace
            assert "route_shaping.intent_null" not in attr_calls
            assert "route_shaping.weights_null" not in attr_calls
            assert "route_shaping.candidate_count_null" not in attr_calls
            assert "route_shaping.candidate_scores_null" not in attr_calls
            assert "route_shaping.iterations_null" not in attr_calls


class TestRequestTracerPartialFailure:
    """Tests for partial traces when failure occurs before intent classification (R10.2)."""

    def test_failure_before_intent_emits_null_fields(self):
        """When a request fails before intent classification, absent fields are null."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer
            from opentelemetry.trace import StatusCode

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.end_trace(success=False, error="empty intent")

            # Collect all set_attribute calls
            attr_calls = {
                call[0][0]: call[0][1]
                for call in mock_span.set_attribute.call_args_list
            }

            # All fields should be marked as null
            assert attr_calls["route_shaping.intent_null"] is True
            assert attr_calls["route_shaping.weights_null"] is True
            assert attr_calls["route_shaping.candidate_count_null"] is True
            assert attr_calls["route_shaping.candidate_scores_null"] is True
            assert attr_calls["route_shaping.iterations_null"] is True

            # Error should be recorded
            assert attr_calls["route_shaping.error"] == "empty intent"

            # Status should be ERROR
            mock_span.set_status.assert_called_once_with(
                StatusCode.ERROR, description="empty intent"
            )
            mock_span.end.assert_called_once()

    def test_failure_after_intent_but_before_candidates(self):
        """When failure occurs after intent but before candidates, only later fields are null."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer
            from opentelemetry.trace import StatusCode

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.set_intent(
                "fun",
                {
                    "curvature": 0.40,
                    "elevation": 0.30,
                    "nature": 0.15,
                    "street_quality": 0.15,
                },
            )
            tracer.end_trace(success=False, error="route_retrieval_failed")

            # Collect all set_attribute calls
            attr_calls = {
                call[0][0]: call[0][1]
                for call in mock_span.set_attribute.call_args_list
            }

            # Intent was set — no null marker for intent or weights
            assert "route_shaping.intent_null" not in attr_calls
            assert "route_shaping.weights_null" not in attr_calls

            # Candidates and iterations were NOT set — null markers present
            assert attr_calls["route_shaping.candidate_count_null"] is True
            assert attr_calls["route_shaping.candidate_scores_null"] is True
            assert attr_calls["route_shaping.iterations_null"] is True

            mock_span.set_status.assert_called_once_with(
                StatusCode.ERROR, description="route_retrieval_failed"
            )
            mock_span.end.assert_called_once()

    def test_end_trace_without_start_is_noop(self):
        """Calling end_trace without start_trace should not raise."""
        from tracing import RequestTracer

        tracer = RequestTracer()
        # Should not raise
        tracer.end_trace(success=False, error="no span")

    def test_failure_with_no_error_message(self):
        """end_trace(success=False) without error message uses default description."""
        with patch("tracing._tracer") as mock_tracer:
            mock_span = MagicMock()
            mock_tracer.start_span.return_value = mock_span

            from tracing import RequestTracer
            from opentelemetry.trace import StatusCode

            tracer = RequestTracer()
            tracer.start_trace()
            tracer.end_trace(success=False)

            mock_span.set_status.assert_called_once_with(
                StatusCode.ERROR, description="unknown error"
            )
            mock_span.end.assert_called_once()
