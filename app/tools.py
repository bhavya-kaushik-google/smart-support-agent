# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Enterprise tool definitions for SmartSupportAgent.

Implements strictly-typed Pydantic schemas, defensive error handling,
simulated order databases, policy knowledge base lookups, and payment gateway refunds.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Simulated In-Memory Database & Knowledge Base
# ---------------------------------------------------------------------------

MOCK_ORDERS_DB: Dict[str, Dict[str, Any]] = {
    "ORD-1001": {
        "order_id": "ORD-1001",
        "customer_id": "CUST-901",
        "customer_email": "jane.doe@example.com",
        "status": "DELIVERED",
        "delivery_date": (datetime.now(timezone.utc) - timedelta(days=5)).strftime("%Y-%m-%d"),
        "total_amount": 35.00,
        "items": [
            {"sku": "SKU-WIRELESS-MOUSE", "name": "Ergonomic Wireless Mouse", "price": 35.00, "qty": 1}
        ],
        "is_refunded": False,
        "tracking_number": "TRK-98234112",
    },
    "ORD-1002": {
        "order_id": "ORD-1002",
        "customer_id": "CUST-902",
        "customer_email": "john.smith@example.com",
        "status": "DELIVERED",
        "delivery_date": (datetime.now(timezone.utc) - timedelta(days=12)).strftime("%Y-%m-%d"),
        "total_amount": 149.99,
        "items": [
            {"sku": "SKU-ANC-HEADPHONES", "name": "Active Noise Cancelling Headphones", "price": 149.99, "qty": 1}
        ],
        "is_refunded": False,
        "tracking_number": "TRK-44589201",
    },
    "ORD-1003": {
        "order_id": "ORD-1003",
        "customer_id": "CUST-903",
        "customer_email": "alice.wonder@example.com",
        "status": "IN_TRANSIT",
        "delivery_date": (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d"),
        "total_amount": 42.50,
        "items": [
            {"sku": "SKU-USB-C-HUB", "name": "7-in-1 USB-C Multiport Hub", "price": 42.50, "qty": 1}
        ],
        "is_refunded": False,
        "tracking_number": "TRK-88129304",
    },
    "ORD-1004": {
        "order_id": "ORD-1004",
        "customer_id": "CUST-904",
        "customer_email": "bob.builder@example.com",
        "status": "DELIVERED",
        "delivery_date": (datetime.now(timezone.utc) - timedelta(days=45)).strftime("%Y-%m-%d"),
        "total_amount": 89.00,
        "items": [
            {"sku": "SKU-MECH-KEYBOARD", "name": "Tenkeyless Mechanical Keyboard", "price": 89.00, "qty": 1}
        ],
        "is_refunded": False,
        "tracking_number": "TRK-11239088",
    },
    "ORD-1005": {
        "order_id": "ORD-1005",
        "customer_id": "CUST-905",
        "customer_email": "charlie.brown@example.com",
        "status": "DELIVERED",
        "delivery_date": (datetime.now(timezone.utc) - timedelta(days=2)).strftime("%Y-%m-%d"),
        "total_amount": 25.00,
        "items": [
            {"sku": "SKU-PHONE-CASE", "name": "Shockproof Slim Phone Case", "price": 25.00, "qty": 1}
        ],
        "is_refunded": True,
        "tracking_number": "TRK-77612349",
    },
}

MOCK_CUSTOMERS_DB: Dict[str, Dict[str, Any]] = {
    "CUST-901": {"name": "Jane Doe", "tier": "Gold", "email": "jane.doe@example.com", "verified": True},
    "CUST-902": {"name": "John Smith", "tier": "VIP", "email": "john.smith@example.com", "verified": True},
    "CUST-903": {"name": "Alice Wonder", "tier": "Standard", "email": "alice.wonder@example.com", "verified": True},
    "CUST-904": {"name": "Bob Builder", "tier": "Standard", "email": "bob.builder@example.com", "verified": True},
    "CUST-905": {"name": "Charlie Brown", "tier": "Standard", "email": "charlie.brown@example.com", "verified": True},
}

MOCK_POLICY_KB: Dict[str, str] = {
    "return_window": "Our standard return and refund window is 30 days from the confirmed delivery date. Items requested after 30 days require manager escalation or warranty inspection.",
    "refund_eligibility": "Refunds are processed for items in original condition, damaged in shipping, defective on arrival, or incorrectly fulfilled. Digital downloads and final sale clearance items are non-refundable.",
    "approval_threshold": "Refund requests under or equal to $50.00 for delivered items within the 30-day window are auto-approved. Refund requests exceeding $50.00 or items outside the 30-day window require manager review (Human-in-the-Loop).",
    "shipping_timeline": "Standard shipping takes 3-5 business days. Express shipping takes 1-2 business days. In-transit orders cannot be refunded until delivery is completed or declared lost by the carrier.",
    "warranty_policy": "All hardware products include a 1-year limited warranty against manufacturing defects. Beyond 30 days from delivery, defective items qualify for warranty replacement rather than direct refund.",
}


# ---------------------------------------------------------------------------
# Pydantic Request & Response Schemas
# ---------------------------------------------------------------------------

class OrderLookupRequest(BaseModel):
    """Schema for looking up order details."""
    order_id: str = Field(
        ...,
        description="The unique identifier of the order, formatted as 'ORD-XXXX' (e.g. 'ORD-1001').",
        examples=["ORD-1001", "ORD-1002"]
    )


class PolicySearchRequest(BaseModel):
    """Schema for querying store policies and knowledge base."""
    query: str = Field(
        ...,
        description="The policy search topic, such as 'return window', 'warranty', 'shipping timeline', or 'refund eligibility'.",
        examples=["return window", "warranty policy", "refund approval threshold"]
    )


class CustomerVerificationRequest(BaseModel):
    """Schema for verifying customer identity."""
    customer_id: Optional[str] = Field(
        default=None,
        description="Customer account ID formatted as 'CUST-XXX' (e.g., 'CUST-901')."
    )
    email: Optional[str] = Field(
        default=None,
        description="Customer email address (e.g., 'jane.doe@example.com')."
    )


class RefundRequest(BaseModel):
    """Schema for executing a customer refund."""
    order_id: str = Field(
        ...,
        description="The unique order ID to refund (e.g., 'ORD-1001')."
    )
    amount: float = Field(
        ...,
        description="The refund amount in USD (must be greater than 0.00 and <= order total).",
        gt=0.0
    )
    reason: str = Field(
        ...,
        description="Customer's explicit reason for requesting the refund (e.g. 'defective item', 'wrong size', 'unsatisfied')."
    )


# ---------------------------------------------------------------------------
# Tool Implementations
# ---------------------------------------------------------------------------

def lookup_order(order_id: str) -> Dict[str, Any]:
    """Look up an existing order by its Order ID to inspect status, delivery date, amount, and items.

    Args:
        order_id: The unique order identifier (e.g. 'ORD-1001').

    Returns:
        A dictionary containing order status, items, delivery details, and refund status.
    """
    clean_id = order_id.strip().upper()
    if not clean_id.startswith("ORD-"):
        clean_id = f"ORD-{clean_id}"

    if clean_id not in MOCK_ORDERS_DB:
        return {
            "status": "not_found",
            "message": f"Order '{order_id}' was not found in our records. Please verify the Order ID (e.g., ORD-1001).",
            "order": None,
        }

    order_info = MOCK_ORDERS_DB[clean_id]
    return {
        "status": "success",
        "message": f"Order {clean_id} retrieved successfully.",
        "order": order_info,
    }


def search_policy_kb(query: str) -> Dict[str, Any]:
    """Search the store customer service knowledge base for return windows, warranty rules, shipping, and refund guidelines.

    Args:
        query: Search keywords or question topic (e.g. 'return window', 'refund policy', 'warranty').

    Returns:
        A dictionary containing relevant policy guidelines and excerpts.
    """
    q_lower = query.lower()
    matches: List[Dict[str, str]] = []

    for key, text in MOCK_POLICY_KB.items():
        key_words = key.split("_")
        if any(w in q_lower for w in key_words) or any(w in text.lower() for w in q_lower.split()):
            matches.append({"topic": key, "policy_text": text})

    if not matches:
        return {
            "status": "general_policy",
            "matched_policies": [
                {"topic": "return_window", "policy_text": MOCK_POLICY_KB["return_window"]},
                {"topic": "approval_threshold", "policy_text": MOCK_POLICY_KB["approval_threshold"]},
            ],
            "message": f"General policies retrieved for query '{query}'."
        }

    return {
        "status": "success",
        "matched_policies": matches,
        "message": f"Found {len(matches)} matching policy topics for '{query}'."
    }


def verify_customer(customer_id: Optional[str] = None, email: Optional[str] = None) -> Dict[str, Any]:
    """Verify customer details and tier in the customer database.

    Args:
        customer_id: Optional customer ID (e.g. 'CUST-901').
        email: Optional customer email (e.g. 'jane.doe@example.com').

    Returns:
        A dictionary with customer profile, verified tier, and status.
    """
    if not customer_id and not email:
        return {
            "status": "error",
            "message": "Please provide either a customer_id or email to verify customer identity.",
            "customer": None,
        }

    for cid, record in MOCK_CUSTOMERS_DB.items():
        if (customer_id and cid.upper() == customer_id.strip().upper()) or (
            email and record["email"].lower() == email.strip().lower()
        ):
            return {
                "status": "verified",
                "customer": {
                    "customer_id": cid,
                    "name": record["name"],
                    "tier": record["tier"],
                    "email": record["email"],
                },
                "message": f"Customer {record['name']} ({record['tier']} Tier) verified."
            }

    return {
        "status": "not_found",
        "message": "Customer profile not found in customer records.",
        "customer": None,
    }


def process_refund_tool(order_id: str, amount: float, reason: str) -> Dict[str, Any]:
    """Executes a financial refund against the payment gateway for an order.

    Args:
        order_id: Unique order ID (e.g., 'ORD-1001').
        amount: Amount to refund in USD.
        reason: Justification for the refund.

    Returns:
        A dictionary indicating execution status, transaction ID, and details.
    """
    clean_id = order_id.strip().upper()
    if clean_id not in MOCK_ORDERS_DB:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Cannot refund: Order '{order_id}' does not exist in payment records.",
        }

    order = MOCK_ORDERS_DB[clean_id]

    if order.get("is_refunded", False):
        return {
            "status": "error",
            "error_code": "ALREADY_REFUNDED",
            "message": f"Order {clean_id} has already been refunded. Duplicate refunds are blocked.",
        }

    if order.get("status") != "DELIVERED":
        return {
            "status": "error",
            "error_code": "ORDER_NOT_DELIVERED",
            "message": f"Order {clean_id} is currently '{order.get('status')}'. Refunds can only be processed after delivery.",
        }

    total_amount = float(order.get("total_amount", 0.0))
    if amount > total_amount:
        return {
            "status": "error",
            "error_code": "EXCEEDS_ORDER_TOTAL",
            "message": f"Requested refund of ${amount:.2f} exceeds total order value of ${total_amount:.2f}.",
        }

    # Mark as refunded in mock DB
    order["is_refunded"] = True
    txn_id = f"TXN-REF-{clean_id}-{int(datetime.now(timezone.utc).timestamp())}"

    return {
        "status": "success",
        "transaction_id": txn_id,
        "order_id": clean_id,
        "refund_amount": amount,
        "reason": reason,
        "message": f"Refund of ${amount:.2f} successfully executed for {clean_id}. Transaction ID: {txn_id}.",
    }
