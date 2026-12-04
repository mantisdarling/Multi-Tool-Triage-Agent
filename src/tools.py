"""Schema validated tool layer implementing deterministic dispatch and input sanitization."""

import hashlib
import re
from types import MappingProxyType
from typing import Any, Callable, Dict, Tuple
from google.genai import types
from pydantic import BaseModel, Field, ValidationError, field_validator
from src.database import CUSTOMERS, ORDERS, REFERENCE_DATE

CATEGORY_KEYWORD_RULES: MappingProxyType[str, Tuple[str, ...]] = MappingProxyType(
    {
        "billing": (
            "refund",
            "return",
            "charge",
            "charged",
            "billing",
            "invoice",
            "duplicate",
            "chargeback",
            "ledger",
            "statement",
        ),
        "shipping": (
            "shipping",
            "shipment",
            "delivery",
            "delivered",
            "tracking",
            "carrier",
            "courier",
            "package",
            "transit",
            "arrived",
        ),
        "bug": (
            "bug",
            "crash",
            "crashes",
            "crashed",
            "error",
            "500",
            "504",
            "timeout",
            "timing out",
            "freezes",
            "freeze",
            "broken",
            "webhook",
            "http",
        ),
    }
)


class CustomerLookupInput(BaseModel):
    """Schema validation for customer email lookup arguments."""

    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def sanitize_email(cls, value: str):
        """Strip whitespace, normalize casing, and check structural email format."""
        sanitized = value.strip().lower()
        local, sep, domain = sanitized.partition("@")
        if not sep or not local or "." not in domain:
            raise ValueError("Malformed email address format")
        return sanitized


class OrderLookupInput(BaseModel):
    """Schema validation for order identifier lookup arguments."""

    order_id: str = Field(min_length=3, max_length=32)

    @field_validator("order_id")
    @classmethod
    def sanitize_order_id(cls, value: str):
        """Strip whitespace, normalize uppercase casing, and verify allowed characters."""
        sanitized = value.strip().upper()
        if not sanitized.replace("_", "").isalnum():
            raise ValueError("Malformed order identifier format")
        return sanitized


class TicketClassificationInput(BaseModel):
    """Schema validation for ticket category classification text."""

    text: str = Field(min_length=3, max_length=5000)

    @field_validator("text")
    @classmethod
    def sanitize_text(cls, value: str):
        """Strip surrounding whitespace and reject empty ticket text."""
        sanitized = value.strip()
        if not sanitized:
            raise ValueError("Ticket text must not be empty")
        return sanitized


class EscalationInput(BaseModel):
    """Schema validation for human escalation reason payloads."""

    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def sanitize_reason(cls, value: str):
        """Strip surrounding whitespace and verify meaningful escalation context."""
        sanitized = value.strip()
        if len(sanitized) < 5:
            raise ValueError("Escalation reason must contain at least five non whitespace characters")
        return sanitized


def lookup_customer(email: str):
    """Retrieve customer account profile and linked order identifiers by email."""
    try:
        validated = CustomerLookupInput(email=email)
    except ValidationError as error:
        return {"status": "error", "message": f"Input validation failure: {error}"}

    record = CUSTOMERS.get(validated.email)
    if record is None:
        return {
            "status": "not_found",
            "message": "No customer record matches the provided email",
        }

    return {
        "status": "success",
        "customer_id": record.customer_id,
        "full_name": record.full_name,
        "email": record.email,
        "account_tier": record.account_tier,
        "order_ids": list(record.order_ids),
    }


def lookup_order_status(order_id: str):
    """Retrieve shipment status, carrier, tracking number, and item summary for an order."""
    try:
        validated = OrderLookupInput(order_id=order_id)
    except ValidationError as error:
        return {"status": "error", "message": f"Input validation failure: {error}"}

    record = ORDERS.get(validated.order_id)
    if record is None:
        return {
            "status": "not_found",
            "message": "No order record matches the provided identifier",
        }

    return {
        "status": "success",
        "order_id": record.order_id,
        "shipping_status": record.status,
        "carrier": record.carrier,
        "tracking_number": record.tracking_number,
        "estimated_delivery": record.estimated_delivery,
        "order_date": record.order_date.isoformat(),
        "delivery_date": record.delivery_date.isoformat() if record.delivery_date else None,
        "items": list(record.items),
        "total_amount_usd": record.total_amount_usd,
    }


def classify_ticket_category(text: str):
    """Classify ticket text into billing, shipping, bug, or other using keyword rules."""
    try:
        validated = TicketClassificationInput(text=text)
    except ValidationError as error:
        return {"status": "error", "message": f"Input validation failure: {error}"}

    normalized_text = validated.text.lower()
    score_breakdown: Dict[str, int] = {}
    matched_keywords: Dict[str, list] = {}

    for category, keywords in CATEGORY_KEYWORD_RULES.items():
        hits = []
        for keyword in keywords:
            pattern = rf"\b{re.escape(keyword)}\b"
            if re.search(pattern, normalized_text):
                hits.append(keyword)
        score_breakdown[category] = len(hits)
        matched_keywords[category] = hits

    best_category = "other"
    best_score = 0
    for category in ("billing", "shipping", "bug"):
        score = score_breakdown[category]
        if score > best_score:
            best_score = score
            best_category = category

    total_hits = sum(score_breakdown.values())
    confidence = round(best_score / total_hits, 2) if total_hits > 0 else 1.0

    return {
        "status": "success",
        "category": best_category,
        "confidence": confidence,
        "matched_keywords": matched_keywords.get(best_category, []),
        "score_breakdown": score_breakdown,
    }


def check_refund_eligibility(order_id: str):
    """Evaluate order refund eligibility against delivery status, final sale flags, and return windows."""
    try:
        validated = OrderLookupInput(order_id=order_id)
    except ValidationError as error:
        return {"status": "error", "message": f"Input validation failure: {error}"}

    record = ORDERS.get(validated.order_id)
    if record is None:
        return {
            "status": "not_found",
            "eligible": False,
            "message": "No order record matches the provided identifier",
        }

    if record.refund_status == "refunded":
        return {
            "status": "ineligible",
            "eligible": False,
            "order_id": record.order_id,
            "refund_status": record.refund_status,
            "reason": "Order has already been refunded",
        }

    if record.is_final_sale:
        return {
            "status": "ineligible",
            "eligible": False,
            "order_id": record.order_id,
            "reason": "Clearance and final sale items are not eligible for refund",
        }

    if record.status != "delivered" or record.delivery_date is None:
        return {
            "status": "ineligible_until_delivered",
            "eligible": False,
            "order_id": record.order_id,
            "shipping_status": record.status,
            "reason": f"Order is currently {record.status} and cannot be refunded before delivery",
        }

    days_since_delivery = (REFERENCE_DATE - record.delivery_date).days
    if days_since_delivery > record.return_window_days:
        return {
            "status": "ineligible",
            "eligible": False,
            "order_id": record.order_id,
            "days_since_delivery": days_since_delivery,
            "return_window_days": record.return_window_days,
            "reason": f"Return window of {record.return_window_days} days has expired ({days_since_delivery} days elapsed)",
        }

    return {
        "status": "eligible",
        "eligible": True,
        "order_id": record.order_id,
        "days_since_delivery": days_since_delivery,
        "return_window_days": record.return_window_days,
        "refundable_amount_usd": record.total_amount_usd,
        "reason": f"Delivered {days_since_delivery} days ago, within the {record.return_window_days} day return window",
    }


def escalate_to_human(reason: str):
    """Route an uncertain, high risk, or policy exception ticket to a human specialist queue."""
    try:
        validated = EscalationInput(reason=reason)
    except ValidationError as error:
        return {"status": "error", "message": f"Input validation failure: {error}"}

    normalized_reason = validated.reason.lower()
    trust_keywords = ("chargeback", "legal", "lawyer", "fraud", "dispute", "duplicate")
    eng_keywords = ("outage", "security", "crash", "500", "504", "webhook", "timeout")

    if any(re.search(rf"\b{re.escape(term)}\b", normalized_reason) for term in trust_keywords):
        assigned_queue = "trust_and_safety"
        target_sla = "30 minutes"
    elif any(re.search(rf"\b{re.escape(term)}\b", normalized_reason) for term in eng_keywords):
        assigned_queue = "engineering_oncall"
        target_sla = "60 minutes"
    else:
        assigned_queue = "senior_support"
        target_sla = "120 minutes"

    digest = hashlib.sha256(normalized_reason.encode("utf-8")).hexdigest()[:8].upper()
    return {
        "status": "escalated",
        "escalation_id": f"ESC_{digest}",
        "assigned_queue": assigned_queue,
        "target_sla": target_sla,
        "reason": validated.reason,
    }


CUSTOMER_TOOL_DECLARATION = types.FunctionDeclaration(
    name="lookup_customer",
    description="Retrieve customer profile, account tier, and associated order IDs from an email address",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "email": types.Schema(
                type=types.Type.STRING,
                description="Customer email address, for example liam.chen@example.com",
            ),
        },
        required=["email"],
    ),
)

ORDER_TOOL_DECLARATION = types.FunctionDeclaration(
    name="lookup_order_status",
    description="Retrieve shipping status, carrier, tracking number, and delivery estimate for an order ID when the ticket asks about a shipment, delivery, or refund",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "order_id": types.Schema(
                type=types.Type.STRING,
                description="Unique order identifier, for example ORD_5001",
            ),
        },
        required=["order_id"],
    ),
)

CLASSIFY_TOOL_DECLARATION = types.FunctionDeclaration(
    name="classify_ticket_category",
    description="Classify support ticket subject and body text into billing, shipping, bug, or other",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "text": types.Schema(
                type=types.Type.STRING,
                description="Combined subject and message body text from the support ticket",
            ),
        },
        required=["text"],
    ),
)

REFUND_TOOL_DECLARATION = types.FunctionDeclaration(
    name="check_refund_eligibility",
    description="Verify whether an order qualifies for a refund based on delivery status, return window, and final sale rules",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "order_id": types.Schema(
                type=types.Type.STRING,
                description="Unique order identifier, for example ORD_5002",
            ),
        },
        required=["order_id"],
    ),
)

ESCALATE_TOOL_DECLARATION = types.FunctionDeclaration(
    name="escalate_to_human",
    description="Escalate a ticket to a human specialist when confidence is low, an order is missing, a software crash or HTTP 500 or 504 bug needs engineering investigation, or billing risk requires manual review",
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "reason": types.Schema(
                type=types.Type.STRING,
                description="Clear summary explaining why human specialist intervention is required",
            ),
        },
        required=["reason"],
    ),
)

GEMINI_TOOLS = [
    types.Tool(
        function_declarations=[
            CUSTOMER_TOOL_DECLARATION,
            ORDER_TOOL_DECLARATION,
            CLASSIFY_TOOL_DECLARATION,
            REFUND_TOOL_DECLARATION,
            ESCALATE_TOOL_DECLARATION,
        ]
    )
]

_TOOL_REGISTRY_MAP: Dict[str, Callable[..., Dict[str, Any]]] = {
    "lookup_customer": lookup_customer,
    "lookup_order_status": lookup_order_status,
    "classify_ticket_category": classify_ticket_category,
    "check_refund_eligibility": check_refund_eligibility,
    "escalate_to_human": escalate_to_human,
}

TOOL_REGISTRY: MappingProxyType[str, Callable[..., Dict[str, Any]]] = MappingProxyType(
    _TOOL_REGISTRY_MAP
)
