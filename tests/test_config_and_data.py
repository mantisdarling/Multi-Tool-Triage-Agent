"""Offline tests covering credential guards, immutable data stores, and ticket ingestion."""

import json
from dataclasses import FrozenInstanceError
from types import MappingProxyType
import pytest
from pydantic import ValidationError
from src.config import get_gemini_api_key, get_model_name
from src.database import CUSTOMERS, ORDERS
from src.tickets import SupportTicket, SupportTicketSchema, format_ticket_query, load_tickets


def test_config_key_validation_guards(monkeypatch):
    """Verify API key validation rejects missing, blank, or placeholder values."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        get_gemini_api_key()

    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    with pytest.raises(RuntimeError, match="whitespace"):
        get_gemini_api_key()

    monkeypatch.setenv("GEMINI_API_KEY", "your_api_key_here")
    with pytest.raises(RuntimeError, match="placeholder"):
        get_gemini_api_key()

    monkeypatch.setenv("GEMINI_API_KEY", "  valid_key_token_9876  ")
    assert get_gemini_api_key() == "valid_key_token_9876"


def test_config_model_name_fallback(monkeypatch):
    """Verify model selector trims configured names and falls back cleanly."""
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert get_model_name() == "gemini-3.5-flash-lite"

    monkeypatch.setenv("GEMINI_MODEL", "   ")
    assert get_model_name() == "gemini-3.5-flash-lite"

    monkeypatch.setenv("GEMINI_MODEL", "  gemini-3.5-flash  ")
    assert get_model_name() == "gemini-3.5-flash"


def test_database_immutability_guarantees():
    """Verify MappingProxyType and frozen dataclasses prevent runtime state mutation."""
    assert isinstance(CUSTOMERS, MappingProxyType)
    assert isinstance(ORDERS, MappingProxyType)

    with pytest.raises(TypeError):
        CUSTOMERS["intruder@example.com"] = None

    with pytest.raises(TypeError):
        ORDERS["FAKE_999"] = None

    customer = CUSTOMERS["maya.kapoor@example.com"]
    with pytest.raises(FrozenInstanceError):
        customer.account_tier = "vip"

    order = ORDERS["ORD_5001"]
    with pytest.raises(FrozenInstanceError):
        order.status = "cancelled"


def test_load_tickets_corpus_and_immutability():
    """Verify tickets.json loads between ten and fifteen valid frozen SupportTicket records."""
    tickets = load_tickets()
    assert isinstance(tickets, tuple)
    assert 10 <= len(tickets) <= 15
    assert all(isinstance(ticket, SupportTicket) for ticket in tickets)

    with pytest.raises(FrozenInstanceError):
        tickets[0].subject = "tampered"


def test_ticket_schema_normalization_and_validation(tmp_path):
    """Verify ticket schema normalizes email and order casing and rejects invalid input."""
    sample_file = tmp_path / "sample_tickets.json"
    sample_file.write_text(
        json.dumps(
            [
                {
                    "ticket_id": "  TKT_900  ",
                    "subject": "  Order check  ",
                    "body": "  Please inspect my order status  ",
                    "customer_email": "  MAYA.KAPOOR@EXAMPLE.COM  ",
                    "order_id": "  ord_5001  ",
                }
            ]
        ),
        encoding="utf-8",
    )

    loaded = load_tickets(sample_file)
    assert len(loaded) == 1
    assert loaded[0].ticket_id == "TKT_900"
    assert loaded[0].customer_email == "maya.kapoor@example.com"
    assert loaded[0].order_id == "ORD_5001"

    formatted = format_ticket_query(loaded[0])
    assert "TKT_900" in formatted
    assert "ORD_5001" in formatted

    with pytest.raises(ValidationError):
        SupportTicketSchema(
            ticket_id="T1",
            subject="Ok",
            body="short",
            customer_email="invalid_email",
            order_id=None,
        )
