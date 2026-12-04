"""Offline unit tests for the bounded multi round triage agent and batch metrics."""

import logging
from types import SimpleNamespace
import pytest
from google.genai import errors as genai_errors
from google.genai import types
from src.agent import TriageResult, parse_triage_response, run_triage_agent
from src.main import compute_batch_summary
from src.tickets import SupportTicket


class FakeModelsEndpoint:
    """Deterministic stub mimicking client.models.generate_content across rounds."""

    def __init__(self, scripted_responses):
        """Store an ordered sequence of scripted model response objects."""
        self._responses = list(scripted_responses)
        self.calls = 0

    def generate_content(self, model, contents, config):
        """Return the next scripted response for each round invocation."""
        if self.calls >= len(self._responses):
            return self._responses[-1]
        response = self._responses[self.calls]
        self.calls += 1
        return response


class FakeGenaiClient:
    """Offline replacement for google.genai.Client."""

    def __init__(self, scripted_responses):
        """Expose a fake models attribute backed by scripted responses."""
        self.models = FakeModelsEndpoint(scripted_responses)


def _tool_response(calls):
    """Build a mock model response requesting one or more function calls."""
    function_calls = [SimpleNamespace(name=name, args=args) for name, args in calls]
    parts = [types.Part.from_function_call(name=name, args=args) for name, args in calls]
    candidate = SimpleNamespace(content=types.Content(role="model", parts=parts))
    return SimpleNamespace(candidates=[candidate], function_calls=function_calls, text=None)


def _text_response(text):
    """Build a terminal mock model response containing grounded reply text."""
    candidate = SimpleNamespace(
        content=types.Content(role="model", parts=[types.Part.from_text(text=text)])
    )
    return SimpleNamespace(candidates=[candidate], function_calls=None, text=text)


def test_agent_multi_round_tool_chaining():
    """Verify agent executes multi round lookups before drafting final grounded reply."""
    ticket = SupportTicket(
        ticket_id="TKT_TEST_1",
        subject="Monitor delivery check",
        body="Where is my 4K monitor order?",
        customer_email="liam.chen@example.com",
        order_id=None,
    )
    fake_client = FakeGenaiClient(
        [
            _tool_response(
                [
                    ("classify_ticket_category", {"text": "Monitor delivery check Where is my 4K monitor order?"}),
                    ("lookup_customer", {"email": "liam.chen@example.com"}),
                ]
            ),
            _tool_response([("lookup_order_status", {"order_id": "ORD_5003"})]),
            _text_response(
                "Category: shipping\n"
                "Draft Reply: Your 27 Inch 4K Monitor (ORD_5003) is out for delivery via FedEx Ground."
            ),
        ]
    )

    result = run_triage_agent(ticket, client=fake_client, show_panels=False)
    assert isinstance(result, TriageResult)
    assert result.suggested_category == "shipping"
    assert result.tools_called == (
        "classify_ticket_category",
        "lookup_customer",
        "lookup_order_status",
    )
    assert result.rounds_used == 3
    assert result.escalated is False
    assert result.hit_safety_cap is False
    assert "ORD_5003" in result.draft_reply


def test_agent_escalation_and_unregistered_tool_isolation():
    """Verify unregistered tool calls return error payloads and escalations are recorded."""
    ticket = SupportTicket(
        ticket_id="TKT_TEST_2",
        subject="Duplicate charge dispute",
        body="My card was charged twice and I opened a dispute.",
        customer_email="elena.rossi@example.com",
        order_id="ORD_5007",
    )
    fake_client = FakeGenaiClient(
        [
            _tool_response([("nonexistent_tool", {"x": 1})]),
            _tool_response(
                [("escalate_to_human", {"reason": "Customer reported duplicate charge dispute"})]
            ),
            _text_response(
                "Category: billing\n"
                "Draft Reply: I have escalated your duplicate charge inquiry to our trust team."
            ),
        ]
    )

    result = run_triage_agent(ticket, client=fake_client, show_panels=False)
    assert result.suggested_category == "billing"
    assert result.escalated is True
    assert "duplicate charge" in (result.escalation_reason or "").lower()
    assert result.tool_trace[0].result["status"] == "error"
    assert "Unregistered tool" in result.tool_trace[0].result["message"]


def test_agent_safety_cap_stops_runaway_loop_and_logs_warning(caplog):
    """Verify bounded loop stops at max_iterations and logs a warning message."""
    ticket = SupportTicket(
        ticket_id="TKT_LOOP",
        subject="Confusing loop ticket",
        body="Check everything repeatedly without stopping.",
        customer_email="maya.kapoor@example.com",
        order_id="ORD_5001",
    )
    looping_response = _tool_response([("lookup_order_status", {"order_id": "ORD_5001"})])
    fake_client = FakeGenaiClient([looping_response])

    with caplog.at_level(logging.WARNING):
        result = run_triage_agent(
            ticket,
            client=fake_client,
            max_iterations=5,
            show_panels=False,
        )

    assert result.hit_safety_cap is True
    assert result.rounds_used == 5
    assert len(result.tools_called) == 5
    assert result.escalated is True
    assert any("Safety cap reached" in record.message for record in caplog.records)


def test_invalid_max_iterations_guard():
    """Verify run_triage_agent rejects non positive iteration bounds."""
    ticket = SupportTicket(
        ticket_id="TKT_BAD_CAP",
        subject="Invalid bound",
        body="Testing boundary guard.",
        customer_email="maya.kapoor@example.com",
        order_id=None,
    )
    with pytest.raises(ValueError, match="at least 1"):
        run_triage_agent(ticket, client=FakeGenaiClient([]), max_iterations=0, show_panels=False)


def test_parse_triage_response_and_batch_summary():
    """Verify structured parser fallback and batch summary aggregation counts."""
    category, reply = parse_triage_response("Unformatted grounded reply text.", ())
    assert category == "other"
    assert reply == "Unformatted grounded reply text."

    sample_results = (
        TriageResult("T1", "shipping", ("classify_ticket_category", "lookup_order_status"), (), "ok", False, None, 2, False, "m"),
        TriageResult("T2", "billing", ("escalate_to_human",), (), "ok", True, "dispute", 2, False, "m"),
    )
    summary = compute_batch_summary(sample_results)
    assert summary.total_tickets == 2
    assert summary.multi_tool_tickets == 1
    assert summary.escalation_count == 1
    assert summary.category_counts["shipping"] == 1
    assert summary.category_counts["billing"] == 1


def test_parse_triage_response_handles_reversed_order():
    """Verify parser strips standalone Category lines when Draft Reply appears first."""
    category, reply = parse_triage_response(
        "Draft Reply: Your order is on the way.\nCategory: shipping",
        (),
    )
    assert category == "shipping"
    assert reply == "Your order is on the way."


def test_agent_empty_candidates_guard(caplog):
    """Verify empty candidate list triggers safe escalation without crashing."""
    ticket = SupportTicket(
        ticket_id="TKT_EMPTY",
        subject="Empty candidate check",
        body="Testing empty response candidate handling.",
        customer_email="maya.kapoor@example.com",
        order_id="ORD_5001",
    )
    empty_response = SimpleNamespace(candidates=[], function_calls=None, text=None)
    fake_client = FakeGenaiClient([empty_response])

    with caplog.at_level(logging.WARNING):
        result = run_triage_agent(ticket, client=fake_client, show_panels=False)

    assert result.escalated is True
    assert result.hit_safety_cap is False
    assert any("no candidate content" in record.message for record in caplog.records)


def test_agent_rate_limit_backoff_retry(monkeypatch, caplog):
    """Verify transient 429 rate limit errors trigger backoff sleep and recover cleanly."""
    sleep_calls = []
    monkeypatch.setattr("src.agent.time.sleep", lambda seconds: sleep_calls.append(seconds))

    ticket = SupportTicket(
        ticket_id="TKT_429",
        subject="Shipping check under rate limit",
        body="Please check order ORD_5001 status.",
        customer_email="maya.kapoor@example.com",
        order_id="ORD_5001",
    )

    class FlakyModelsEndpoint:
        """Raise 429 on first call, then return a valid terminal response."""

        def __init__(self):
            self.attempts = 0

        def generate_content(self, model, contents, config):
            self.attempts += 1
            if self.attempts == 1:
                raise genai_errors.APIError(
                    429,
                    {"error": {"code": 429, "message": "Rate limit exceeded. Please retry in 10s."}},
                )
            return _text_response("Category: shipping\nDraft Reply: Order ORD_5001 is in transit.")

    fake_client = SimpleNamespace(models=FlakyModelsEndpoint())

    with caplog.at_level(logging.WARNING):
        result = run_triage_agent(ticket, client=fake_client, show_panels=False)

    assert result.suggested_category == "shipping"
    assert "ORD_5001" in result.draft_reply
    assert len(sleep_calls) == 1
    assert sleep_calls[0] == 12.0
    assert any("Rate limit encountered" in record.message for record in caplog.records)
