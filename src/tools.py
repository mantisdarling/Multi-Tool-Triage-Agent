"""Schema validated tool layer implementing deterministic dispatch and input sanitization."""

from types import MappingProxyType
from typing import Any, Callable, Dict
from google.genai import types
from pydantic import BaseModel, Field, ValidationError, field_validator
from src.database import CUSTOMERS, ORDERS


class CustomerLookupInput(BaseModel):
    """Schema validation for customer email lookup arguments."""

    email: str = Field(min_length=5, max_length=254)

    @field_validator("email")
    @classmethod
    def sanitize_email(cls, value: str):
        """Strip whitespace, normalize casing, and check structural email format."""
        sanitized = value.strip().lower()
        if "@" not in sanitized or "." not in sanitized:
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
    description="Retrieve shipping status, carrier, tracking number, and delivery estimate for an order ID",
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

GEMINI_TOOLS = [
    types.Tool(
        function_declarations=[
            CUSTOMER_TOOL_DECLARATION,
            ORDER_TOOL_DECLARATION,
        ]
    )
]

_TOOL_REGISTRY_MAP: Dict[str, Callable[..., Dict[str, Any]]] = {
    "lookup_customer": lookup_customer,
    "lookup_order_status": lookup_order_status,
}

TOOL_REGISTRY: MappingProxyType[str, Callable[..., Dict[str, Any]]] = MappingProxyType(
    _TOOL_REGISTRY_MAP
)
