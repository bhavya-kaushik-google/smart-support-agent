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

"""Unit tests for SmartSupportAgent tools, Pydantic schemas, and HITL execution stops."""

import pytest
from app.tools import (
    lookup_order,
    search_policy_kb,
    verify_customer,
    process_refund_tool,
    refund_requires_manager_approval,
    OrderLookupRequest,
    PolicySearchRequest,
    RefundRequest,
    MOCK_ORDERS_DB,
)


def test_pydantic_schemas():
    """Test Pydantic models with validation rules."""
    req = OrderLookupRequest(order_id="1001")
    assert req.order_id == "ORD-1001"

    policy_req = PolicySearchRequest(query="return policy", topic="return_window")
    assert policy_req.query == "return policy"

    refund_req = RefundRequest(order_id="1001", amount=25.0, reason="damaged item")
    assert refund_req.order_id == "ORD-1001"
    assert refund_req.amount == 25.0


def test_lookup_order_success():
    """Test retrieving an existing order with exact and lowercase ID."""
    result = lookup_order("ORD-1001")
    assert result["status"] == "success"
    assert result["order"]["order_id"] == "ORD-1001"
    assert result["order"]["total_amount"] == 35.00

    # Test auto-prefix normalization
    result_lower = lookup_order("1001")
    assert result_lower["status"] == "success"
    assert result_lower["order"]["order_id"] == "ORD-1001"


def test_lookup_order_not_found():
    """Test retrieving a non-existent order returns structured error."""
    result = lookup_order("ORD-9999")
    assert result["status"] == "not_found"
    assert result["order"] is None
    assert "not found" in result["message"].lower()


def test_search_policy_kb_matches():
    """Test searching persistent vector policy database."""
    result = search_policy_kb("return window")
    assert result["status"] == "success"
    assert len(result["matched_policies"]) >= 1
    assert any("30 days" in p["policy_text"] for p in result["matched_policies"])


def test_verify_customer():
    """Test customer verification by ID and email."""
    by_id = verify_customer(customer_id="CUST-901")
    assert by_id["status"] == "verified"
    assert by_id["customer"]["name"] == "Jane Doe"
    assert by_id["customer"]["tier"] == "Gold"

    by_email = verify_customer(email="john.smith@example.com")
    assert by_email["status"] == "verified"
    assert by_email["customer"]["name"] == "John Smith"
    assert by_email["customer"]["tier"] == "VIP"

    not_found = verify_customer(customer_id="CUST-UNKNOWN")
    assert not_found["status"] == "not_found"


def test_process_refund_tool_flow():
    """Test complete refund processing lifecycle and code-level HITL execution stop."""
    # Reset mock order state for test
    MOCK_ORDERS_DB["ORD-1001"]["is_refunded"] = False

    # 1. Successful auto-approved refund (<= $50)
    res = process_refund_tool(order_id="ORD-1001", amount=35.00, reason="Defective product")
    assert res["status"] == "success"
    assert "TXN-REF-ORD-1001" in res["transaction_id"]
    assert res["refund_amount"] == 35.00

    # 2. Block duplicate refund
    dup_res = process_refund_tool(order_id="ORD-1001", amount=35.00, reason="Second attempt")
    assert dup_res["status"] == "error"
    assert dup_res["error_code"] == "ALREADY_REFUNDED"

    # 3. Code-Level HITL Execution Stop (> $50.00)
    MOCK_ORDERS_DB["ORD-1002"]["is_refunded"] = False
    hitl_res = process_refund_tool(order_id="ORD-1002", amount=149.99, reason="High value return")
    assert hitl_res["status"] == "requires_human_approval"
    assert hitl_res["requires_hitl"] is True
    assert hitl_res["error_code"] == "HITL_APPROVAL_REQUIRED"
    assert refund_requires_manager_approval(amount=149.99) is True
    assert refund_requires_manager_approval(amount=35.00) is False

    # 4. Block refund on IN_TRANSIT order
    in_transit_res = process_refund_tool(order_id="ORD-1003", amount=42.50, reason="Want refund before delivery")
    assert in_transit_res["status"] == "error"
    assert in_transit_res["error_code"] == "ORDER_NOT_DELIVERED"
