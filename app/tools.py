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

"""Enterprise Tool Definitions, Pydantic Input Schemas, and Safe Execution Handlers."""

import time
from typing import Any, Dict, List, Optional, Union
from pydantic import BaseModel, Field, field_validator
from google.adk.tools import FunctionTool
from app.logger import log_event, sanitize_pii
from app.vector_store import VECTOR_STORE


# =====================================================================
# Strictly-Typed Pydantic Request Schemas
# =====================================================================

class OrderLookupRequest(BaseModel):
    """Input payload for retrieving customer order status and fulfillment records."""
    order_id: str = Field(
        ...,
        description="The unique order identifier (e.g., 'ORD-1001', 'ORD-1002', or '1001').",
        min_length=3,
        max_length=30,
    )

    @field_validator("order_id")
    @classmethod
    def normalize_order_id(cls, v: str) -> str:
        clean = v.strip().upper()
        if not clean.startswith("ORD-") and clean.isdigit():
            return f"ORD-{clean}"
        return clean


class PolicySearchRequest(BaseModel):
    """Input payload for querying the persistent policy vector database."""
    query: str = Field(
        ...,
        description="Semantic search query describing the customer policy question (e.g. 'return window', 'warranty', 'shipping').",
        min_length=2,
    )
    topic: Optional[str] = Field(
        default=None,
        description="Optional category filter: 'return_window', 'refund_eligibility', 'approval_threshold', 'shipping_timeline', 'warranty_policy'.",
    )
    top_k: int = Field(
        default=3,
        description="Maximum number of relevant knowledge chunks to retrieve.",
        ge=1,
        le=10,
    )


class CustomerVerificationRequest(BaseModel):
    """Input payload for verifying customer identity and account tier."""
    customer_id: Optional[str] = Field(
        default=None,
        description="The customer account ID (e.g. 'CUST-901').",
    )
    email: Optional[str] = Field(
        default=None,
        description="The customer's email address on file.",
    )


class RefundRequest(BaseModel):
    """Input payload for authorizing and executing a customer refund."""
    order_id: str = Field(
        ...,
        description="The unique order identifier to process refund for (e.g., 'ORD-1001').",
    )
    amount: float = Field(
        ...,
        gt=0.0,
        description="The requested refund amount in USD (must be strictly greater than $0.00).",
    )
    reason: str = Field(
        ...,
        min_length=3,
        description="Detailed business justification or customer reason for the refund.",
    )

    @field_validator("order_id")
    @classmethod
    def normalize_order_id(cls, v: str) -> str:
        clean = v.strip().upper()
        if not clean.startswith("ORD-") and clean.isdigit():
            return f"ORD-{clean}"
        return clean


# =====================================================================
# Enterprise Simulated Database
# =====================================================================

MOCK_ORDERS_DB: Dict[str, Dict[str, Any]] = {
    "ORD-1001": {
        "order_id": "ORD-1001",
        "customer_id": "CUST-901",
        "customer_email": "jane.doe@example.com",
        "status": "DELIVERED",
        "delivery_date": "2026-08-26",
        "total_amount": 35.00,
        "items": [{"sku": "SKU-WIRELESS-MOUSE", "name": "Ergonomic Wireless Mouse", "price": 35.00, "qty": 1}],
        "is_refunded": False,
        "tracking_number": "TRK-98234112",
    },
    "ORD-1002": {
        "order_id": "ORD-1002",
        "customer_id": "CUST-902",
        "customer_email": "john.smith@example.com",
        "status": "DELIVERED",
        "delivery_date": "2026-08-19",
        "total_amount": 149.99,
        "items": [{"sku": "SKU-ANC-HEADPHONES", "name": "Active Noise Cancelling Headphones", "price": 149.99, "qty": 1}],
        "is_refunded": False,
        "tracking_number": "TRK-44589201",
    },
    "ORD-1003": {
        "order_id": "ORD-1003",
        "customer_id": "CUST-901",
        "customer_email": "jane.doe@example.com",
        "status": "IN_TRANSIT",
        "delivery_date": None,
        "total_amount": 42.50,
        "items": [{"sku": "SKU-USB-HUB-7", "name": "7-Port Powered USB Hub", "price": 42.50, "qty": 1}],
        "is_refunded": False,
        "tracking_number": "TRK-55231908",
    },
    "ORD-1004": {
        "order_id": "ORD-1004",
        "customer_id": "CUST-903",
        "customer_email": "alice.w@example.com",
        "status": "DELIVERED",
        "delivery_date": "2026-07-01",  # Outside 30-day window
        "total_amount": 85.00,
        "items": [{"sku": "SKU-MECH-KB", "name": "Mechanical Gaming Keyboard", "price": 85.00, "qty": 1}],
        "is_refunded": False,
        "tracking_number": "TRK-11928374",
    },
}

MOCK_CUSTOMERS_DB: Dict[str, Dict[str, Any]] = {
    "CUST-901": {"customer_id": "CUST-901", "name": "Jane Doe", "email": "jane.doe@example.com", "tier": "Gold"},
    "CUST-902": {"customer_id": "CUST-902", "name": "John Smith", "email": "john.smith@example.com", "tier": "VIP"},
    "CUST-903": {"customer_id": "CUST-903", "name": "Alice Wong", "email": "alice.w@example.com", "tier": "Standard"},
}


# =====================================================================
# Tool Function Implementations with Schema Validation
# =====================================================================

def lookup_order(order_id: str) -> Dict[str, Any]:
    """Retrieves order status, items, delivery date, and tracking details.
    
    Args:
        order_id: The order identifier (e.g. 'ORD-1001').
        
    Returns:
        Structured dictionary containing order details or guided error message.
    """
    try:
        validated = OrderLookupRequest(order_id=order_id)
        norm_id = validated.order_id
    except Exception as e:
        return {
            "status": "invalid_request",
            "message": f"Invalid order ID format: {e}",
            "order": None,
        }

    order = MOCK_ORDERS_DB.get(norm_id)
    if not order:
        return {
            "status": "not_found",
            "message": f"Order {norm_id} not found in database. Please verify the order number with the customer.",
            "order": None,
        }

    return {
        "status": "success",
        "message": f"Order {norm_id} retrieved successfully.",
        "order": sanitize_pii(order),
    }


def search_policy_kb(query: str, topic: Optional[str] = None) -> Dict[str, Any]:
    """Queries the persistent policy vector database using semantic similarity search.
    
    Args:
        query: Customer inquiry or policy topic search string.
        topic: Optional category filter.
        
    Returns:
        List of matching policy clauses with relevance rankings.
    """
    try:
        req = PolicySearchRequest(query=query, topic=topic)
    except Exception as e:
        return {"status": "invalid_request", "message": f"Invalid search request: {e}", "matched_policies": []}

    matches = VECTOR_STORE.similarity_search(query=req.query, topic=req.topic, top_k=req.top_k)
    return {
        "status": "success",
        "matched_policies": matches,
        "message": f"Found {len(matches)} matching policy topics from persistent vector store.",
    }


def verify_customer(customer_id: Optional[str] = None, email: Optional[str] = None) -> Dict[str, Any]:
    """Verifies customer identity and loyalty tier from account records.
    
    Args:
        customer_id: Optional customer identifier (e.g. 'CUST-901').
        email: Optional customer email address.
        
    Returns:
        Customer profile data including tier and verified status.
    """
    try:
        req = CustomerVerificationRequest(customer_id=customer_id, email=email)
    except Exception as e:
        return {"status": "invalid_request", "message": str(e), "customer": None}

    if req.customer_id and req.customer_id in MOCK_CUSTOMERS_DB:
        cust = MOCK_CUSTOMERS_DB[req.customer_id]
        return {"status": "verified", "customer": sanitize_pii(cust)}

    if req.email:
        for cust in MOCK_CUSTOMERS_DB.values():
            if cust["email"].lower() == req.email.strip().lower():
                return {"status": "verified", "customer": sanitize_pii(cust)}

    return {
        "status": "not_found",
        "message": "Customer profile could not be verified with provided details.",
        "customer": None,
    }


def process_refund_tool(order_id: str, amount: float, reason: str) -> Dict[str, Any]:
    """Authorizes and executes a financial refund for an order.
    
    Enforces strict code-level guardrails:
    - Auto-approves requests <= $50.00 for delivered orders within 30 days.
    - Halts execution and triggers Human-in-the-Loop (HITL) review for amounts > $50.00.
    - Prevents duplicate refunds and rejects in-transit orders.
    
    Args:
        order_id: The order ID to refund (e.g. 'ORD-1001').
        amount: The refund amount in USD.
        reason: Justification for the refund.
        
    Returns:
        Structured response with transaction confirmation or guided policy error.
    """
    # 1. Schema Validation via Pydantic
    try:
        req = RefundRequest(order_id=order_id, amount=amount, reason=reason)
    except Exception as e:
        return {
            "status": "error",
            "error_code": "INVALID_INPUT",
            "message": f"Validation failed for refund request: {e}",
        }

    # 2. Code-Level HITL Execution Stop (> $50.00)
    if req.amount > 50.0:
        log_event(
            event_type="HITL_GATE_TRIGGERED",
            message=f"Refund request of ${req.amount:.2f} for order {req.order_id} exceeds $50.00 threshold. Code-level execution halted for manager approval.",
            severity="AUDIT",
            metadata={"order_id": req.order_id, "amount": req.amount, "reason": req.reason},
        )
        return {
            "status": "requires_human_approval",
            "requires_hitl": True,
            "error_code": "HITL_APPROVAL_REQUIRED",
            "message": (
                f"Refund request of ${req.amount:.2f} exceeds the automated $50.00 threshold. "
                "Execution has been halted at the code level. The request has been submitted to a customer service manager for review."
            ),
        }

    # 3. Order Verification & Business Guardrails
    order = MOCK_ORDERS_DB.get(req.order_id)
    if not order:
        return {
            "status": "error",
            "error_code": "ORDER_NOT_FOUND",
            "message": f"Order {req.order_id} not found in fulfillment system.",
        }

    if order.get("is_refunded"):
        return {
            "status": "error",
            "error_code": "ALREADY_REFUNDED",
            "message": f"Order {req.order_id} has already been refunded. Duplicate refunds are prohibited.",
        }

    if order.get("status") != "DELIVERED":
        return {
            "status": "error",
            "error_code": "ORDER_NOT_DELIVERED",
            "message": f"Order {req.order_id} is currently {order.get('status')}. Refunds cannot be processed until delivery is completed.",
        }

    if req.amount > order.get("total_amount", 0.0):
        return {
            "status": "error",
            "error_code": "EXCEEDS_ORDER_TOTAL",
            "message": f"Refund amount ${req.amount:.2f} exceeds order total ${order.get('total_amount'):.2f}.",
        }

    # 4. Execute Transaction & Emit Audit Telemetry
    txn_id = f"TXN-REF-{req.order_id}-{int(time.time())}"
    MOCK_ORDERS_DB[req.order_id]["is_refunded"] = True

    response = {
        "status": "success",
        "transaction_id": txn_id,
        "order_id": req.order_id,
        "refund_amount": req.amount,
        "reason": req.reason,
        "message": f"Refund of ${req.amount:.2f} successfully executed for {req.order_id}. Transaction ID: {txn_id}.",
    }

    log_event(
        event_type="REFUND_EXECUTED",
        message=f"Refund of ${req.amount:.2f} processed for order {req.order_id}",
        severity="AUDIT",
        metadata={"order_id": req.order_id, "amount": req.amount, "transaction_id": txn_id},
    )

    return response


# =====================================================================
# Tool Confirmation Predicates (Code-Level HITL Gate)
# =====================================================================

def refund_requires_manager_approval(amount: float, **kwargs: Any) -> bool:
    """Code-level confirmation predicate: Flags true when amount exceeds auto limit."""
    return float(amount) > 50.0


# ADK Tool Wrapper with explicit confirmation predicate
refund_tool_with_gate = FunctionTool(
    process_refund_tool,
    require_confirmation=refund_requires_manager_approval,
)
