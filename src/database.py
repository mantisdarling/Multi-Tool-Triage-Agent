"""Immutable backend data store encapsulating customer, order, and refund policy state."""

from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import Optional, Tuple

REFERENCE_DATE = date(2026, 12, 1)


@dataclass(frozen=True)
class CustomerRecord:
    """Immutable record representing customer account metadata."""

    customer_id: str
    full_name: str
    email: str
    account_tier: str
    order_ids: Tuple[str, ...]


@dataclass(frozen=True)
class OrderRecord:
    """Immutable record representing order shipment and refund eligibility state."""

    order_id: str
    customer_email: str
    order_date: date
    delivery_date: Optional[date]
    status: str
    carrier: str
    tracking_number: str
    estimated_delivery: str
    items: Tuple[str, ...]
    total_amount_usd: float
    return_window_days: int
    is_final_sale: bool
    refund_status: str


_CUSTOMERS_STORE = {
    "maya.kapoor@example.com": CustomerRecord(
        customer_id="CUST_2001",
        full_name="Maya Kapoor",
        email="maya.kapoor@example.com",
        account_tier="gold",
        order_ids=("ORD_5001", "ORD_5002"),
    ),
    "liam.chen@example.com": CustomerRecord(
        customer_id="CUST_2002",
        full_name="Liam Chen",
        email="liam.chen@example.com",
        account_tier="platinum",
        order_ids=("ORD_5003", "ORD_5004"),
    ),
    "sara.bennett@example.com": CustomerRecord(
        customer_id="CUST_2003",
        full_name="Sara Bennett",
        email="sara.bennett@example.com",
        account_tier="silver",
        order_ids=("ORD_5005",),
    ),
    "dev.nair@example.com": CustomerRecord(
        customer_id="CUST_2004",
        full_name="Dev Nair",
        email="dev.nair@example.com",
        account_tier="gold",
        order_ids=("ORD_5006",),
    ),
    "elena.rossi@example.com": CustomerRecord(
        customer_id="CUST_2005",
        full_name="Elena Rossi",
        email="elena.rossi@example.com",
        account_tier="platinum",
        order_ids=("ORD_5007",),
    ),
    "omar.farooq@example.com": CustomerRecord(
        customer_id="CUST_2006",
        full_name="Omar Farooq",
        email="omar.farooq@example.com",
        account_tier="bronze",
        order_ids=("ORD_5008",),
    ),
    "noah.kim@example.com": CustomerRecord(
        customer_id="CUST_2007",
        full_name="Noah Kim",
        email="noah.kim@example.com",
        account_tier="gold",
        order_ids=("ORD_5009",),
    ),
    "anita.desai@example.com": CustomerRecord(
        customer_id="CUST_2008",
        full_name="Anita Desai",
        email="anita.desai@example.com",
        account_tier="silver",
        order_ids=(),
    ),
}

_ORDERS_STORE = {
    "ORD_5001": OrderRecord(
        order_id="ORD_5001",
        customer_email="maya.kapoor@example.com",
        order_date=date(2026, 11, 26),
        delivery_date=None,
        status="in_transit",
        carrier="BlueDart Express",
        tracking_number="BD99420118",
        estimated_delivery="December 4, 2026",
        items=("Mechanical Keyboard",),
        total_amount_usd=129.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
    "ORD_5002": OrderRecord(
        order_id="ORD_5002",
        customer_email="maya.kapoor@example.com",
        order_date=date(2026, 11, 10),
        delivery_date=date(2026, 11, 18),
        status="delivered",
        carrier="Delhivery",
        tracking_number="DL44019822",
        estimated_delivery="November 18, 2026",
        items=("USB C Docking Station",),
        total_amount_usd=79.5,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
    "ORD_5003": OrderRecord(
        order_id="ORD_5003",
        customer_email="liam.chen@example.com",
        order_date=date(2026, 11, 27),
        delivery_date=None,
        status="out_for_delivery",
        carrier="FedEx Ground",
        tracking_number="FX77201933",
        estimated_delivery="December 1, 2026",
        items=("27 Inch 4K Monitor",),
        total_amount_usd=420.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
    "ORD_5004": OrderRecord(
        order_id="ORD_5004",
        customer_email="liam.chen@example.com",
        order_date=date(2026, 9, 25),
        delivery_date=date(2026, 10, 2),
        status="delivered",
        carrier="DHL Express",
        tracking_number="DH11930455",
        estimated_delivery="October 2, 2026",
        items=("Ergonomic Desk Chair",),
        total_amount_usd=349.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
    "ORD_5005": OrderRecord(
        order_id="ORD_5005",
        customer_email="sara.bennett@example.com",
        order_date=date(2026, 11, 20),
        delivery_date=date(2026, 11, 24),
        status="delivered",
        carrier="BlueDart Express",
        tracking_number="BD88310499",
        estimated_delivery="November 24, 2026",
        items=("Clearance Studio Headphones",),
        total_amount_usd=59.0,
        return_window_days=30,
        is_final_sale=True,
        refund_status="none",
    ),
    "ORD_5006": OrderRecord(
        order_id="ORD_5006",
        customer_email="dev.nair@example.com",
        order_date=date(2026, 11, 28),
        delivery_date=None,
        status="in_transit",
        carrier="FedEx Express",
        tracking_number="FX55102944",
        estimated_delivery="December 3, 2026",
        items=("Standing Desk Converter",),
        total_amount_usd=215.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
    "ORD_5007": OrderRecord(
        order_id="ORD_5007",
        customer_email="elena.rossi@example.com",
        order_date=date(2026, 11, 12),
        delivery_date=date(2026, 11, 15),
        status="delivered",
        carrier="UPS Ground",
        tracking_number="UP33901288",
        estimated_delivery="November 15, 2026",
        items=("Wireless Trackpad", "Laptop Stand"),
        total_amount_usd=164.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="refunded",
    ),
    "ORD_5008": OrderRecord(
        order_id="ORD_5008",
        customer_email="omar.farooq@example.com",
        order_date=date(2026, 11, 30),
        delivery_date=None,
        status="processing",
        carrier="Delhivery",
        tracking_number="PENDING",
        estimated_delivery="December 6, 2026",
        items=("Webcam Pro 4K",),
        total_amount_usd=139.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
    "ORD_5009": OrderRecord(
        order_id="ORD_5009",
        customer_email="noah.kim@example.com",
        order_date=date(2026, 11, 14),
        delivery_date=date(2026, 11, 19),
        status="delivered",
        carrier="UPS Ground",
        tracking_number="UP66412090",
        estimated_delivery="November 19, 2026",
        items=("Smart Desk Lamp",),
        total_amount_usd=89.0,
        return_window_days=30,
        is_final_sale=False,
        refund_status="none",
    ),
}

CUSTOMERS = MappingProxyType(_CUSTOMERS_STORE)
ORDERS = MappingProxyType(_ORDERS_STORE)
