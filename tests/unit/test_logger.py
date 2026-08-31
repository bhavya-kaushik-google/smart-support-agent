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

"""Unit tests for Observability, PII sanitization, and structured logging."""

from app.logger import sanitize_pii, log_event, mask_email


def test_mask_email():
    """Test email masking utility."""
    assert mask_email("jane.doe@example.com") == "j***e@example.com"
    assert mask_email("a@example.com") == "a***@example.com"


def test_sanitize_pii_string():
    """Test string PII sanitization for credit cards, emails, phones, SSNs."""
    # Credit Card
    cc_text = "Please charge my card 4532-1488-9231-9821 for the order."
    sanitized_cc = sanitize_pii(cc_text)
    assert "4532-1488-9231-9821" not in sanitized_cc
    assert "[CREDIT_CARD_REDACTED]" in sanitized_cc

    # Phone Number
    phone_text = "Call me at +1 (555) 234-5678 regarding the return."
    sanitized_phone = sanitize_pii(phone_text)
    assert "(555) 234-5678" not in sanitized_phone
    assert "[PHONE_REDACTED]" in sanitized_phone

    # SSN
    ssn_text = "Identity verification SSN: 123-45-6789."
    sanitized_ssn = sanitize_pii(ssn_text)
    assert "123-45-6789" not in sanitized_ssn
    assert "[SSN_REDACTED]" in sanitized_ssn


def test_sanitize_pii_nested_dict():
    """Test recursive sanitization on nested data structures."""
    payload = {
        "user": {
            "name": "Jane Doe",
            "email": "jane.doe@example.com",
            "card": "4111 2222 3333 4444",
        },
        "items": ["Item A", "Call +1-800-555-0199 for support"],
    }
    sanitized = sanitize_pii(payload)
    assert sanitized["user"]["name"] == "Jane Doe"
    assert "4111 2222 3333 4444" not in str(sanitized)
    assert "[CREDIT_CARD_REDACTED]" in sanitized["user"]["card"]
    assert "j***e@example.com" in sanitized["user"]["email"]
    assert "[PHONE_REDACTED]" in sanitized["items"][1]


def test_log_event_structure():
    """Test structured log event formatting."""
    event = log_event(
        event_type="AUDIT_TEST",
        message="User requested refund with card 4111 2222 3333 4444",
        severity="AUDIT",
        session_id="test-session-123",
        user_id="CUST-901",
        intent="refund_request",
        metadata={"amount": 35.0, "notes": "Email me at customer@example.com"},
    )
    assert event["service"] == "SmartSupportAgent"
    assert event["severity"] == "AUDIT"
    assert event["event_type"] == "AUDIT_TEST"
    assert event["session_id"] == "test-session-123"
    assert "4111 2222 3333 4444" not in event["message"]
    assert "[CREDIT_CARD_REDACTED]" in event["message"]
    assert "c***r@example.com" in str(event["metadata"])
