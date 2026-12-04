"""Offline unit test suite verifying all five triage tools, validation, and registry locks."""

from types import MappingProxyType
import pytest
from src.tools import (
    TOOL_REGISTRY,
    check_refund_eligibility,
    classify_ticket_category,
    escalate_to_human,
    lookup_customer,
    lookup_order_status,
)


def test_lookup_customer_success_and_normalization():
    """Verify customer lookup normalizes whitespace and casing and returns linked orders."""
    result = lookup_customer("   LIAM.CHEN@EXAMPLE.COM   ")
    assert result["status"] == "success"
    assert result["customer_id"] == "CUST_2002"
    assert result["full_name"] == "Liam Chen"
    assert result["account_tier"] == "platinum"
    assert result["order_ids"] == ["ORD_5003", "ORD_5004"]


def test_lookup_customer_missing_and_invalid():
    """Verify missing customer returns not_found and malformed email fails validation."""
    missing = lookup_customer("nobody@example.com")
    assert missing["status"] == "not_found"

    invalid = lookup_customer("not_an_email")
    assert invalid["status"] == "error"
    assert "Input validation failure" in invalid["message"]

    missing_domain_dot = lookup_customer("john.doe@localhost")
    assert missing_domain_dot["status"] == "error"
    assert "Input validation failure" in missing_domain_dot["message"]


def test_lookup_order_status_success_missing_and_invalid():
    """Verify order lookup normalizes IDs and handles missing or invalid identifiers."""
    found = lookup_order_status("  ord_5001  ")
    assert found["status"] == "success"
    assert found["order_id"] == "ORD_5001"
    assert found["shipping_status"] == "in_transit"
    assert found["carrier"] == "BlueDart Express"

    missing = lookup_order_status("ORD_9999")
    assert missing["status"] == "not_found"

    invalid = lookup_order_status("!!")
    assert invalid["status"] == "error"
    assert "Input validation failure" in invalid["message"]


def test_classify_ticket_category_all_four_buckets():
    """Verify keyword classification covers billing, shipping, bug, and other."""
    billing = classify_ticket_category("Please issue a refund for my duplicate invoice charge")
    assert billing["status"] == "success"
    assert billing["category"] == "billing"
    assert "refund" in billing["matched_keywords"]

    shipping = classify_ticket_category("Where is my package tracking update from the courier")
    assert shipping["status"] == "success"
    assert shipping["category"] == "shipping"
    assert "tracking" in shipping["matched_keywords"]

    bug = classify_ticket_category("The checkout page freezes with HTTP 500 internal error")
    assert bug["status"] == "success"
    assert bug["category"] == "bug"
    assert "500" in bug["matched_keywords"]

    other = classify_ticket_category("We would like to discuss corporate bulk onboarding")
    assert other["status"] == "success"
    assert other["category"] == "other"
    assert other["matched_keywords"] == []


def test_classify_ticket_category_validation_guard():
    """Verify blank or short text fails classification schema validation cleanly."""
    result = classify_ticket_category("   ")
    assert result["status"] == "error"
    assert "Input validation failure" in result["message"]


def test_check_refund_eligibility_policy_branches():
    """Verify refund eligibility covers eligible, expired, final sale, in transit, and refunded."""
    eligible = check_refund_eligibility("ORD_5002")
    assert eligible["status"] == "eligible"
    assert eligible["eligible"] is True
    assert eligible["days_since_delivery"] == 13
    assert eligible["refundable_amount_usd"] == 79.5

    expired = check_refund_eligibility("ORD_5004")
    assert expired["status"] == "ineligible"
    assert expired["eligible"] is False
    assert "expired" in expired["reason"]

    final_sale = check_refund_eligibility("ORD_5005")
    assert final_sale["status"] == "ineligible"
    assert final_sale["eligible"] is False
    assert "final sale" in final_sale["reason"]

    in_transit = check_refund_eligibility("ORD_5006")
    assert in_transit["status"] == "ineligible_until_delivered"
    assert in_transit["eligible"] is False

    already_refunded = check_refund_eligibility("ORD_5007")
    assert already_refunded["status"] == "ineligible"
    assert already_refunded["eligible"] is False
    assert "already been refunded" in already_refunded["reason"]

    missing = check_refund_eligibility("ORD_9999")
    assert missing["status"] == "not_found"
    assert missing["eligible"] is False


def test_escalate_to_human_routing_and_validation():
    """Verify deterministic queue routing and validation errors for escalation tool."""
    trust = escalate_to_human("Customer initiated bank chargeback dispute")
    assert trust["status"] == "escalated"
    assert trust["assigned_queue"] == "trust_and_safety"
    assert trust["escalation_id"].startswith("ESC_")

    engineering = escalate_to_human("Webhook timeout and HTTP 500 failure on checkout")
    assert engineering["status"] == "escalated"
    assert engineering["assigned_queue"] == "engineering_oncall"

    support = escalate_to_human("Customer provided conflicting order expectations")
    assert support["status"] == "escalated"
    assert support["assigned_queue"] == "senior_support"

    invalid = escalate_to_human("   ")
    assert invalid["status"] == "error"
    assert "Input validation failure" in invalid["message"]


def test_tool_registry_completeness_and_immutability():
    """Verify TOOL_REGISTRY exposes all five tools and blocks runtime modification."""
    assert isinstance(TOOL_REGISTRY, MappingProxyType)
    expected_tools = {
        "lookup_customer",
        "lookup_order_status",
        "classify_ticket_category",
        "check_refund_eligibility",
        "escalate_to_human",
    }
    assert set(TOOL_REGISTRY.keys()) == expected_tools

    with pytest.raises(TypeError):
        TOOL_REGISTRY["malicious_tool"] = lambda: None
