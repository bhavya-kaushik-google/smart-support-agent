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

"""Observability and Telemetry Engine for SmartSupportAgent.

Provides structured JSON audit logging, real-time PII sanitization (scrubbing
credit cards, emails, phone numbers, and auth tokens), and Cloud Trace integration.
"""

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# Setup standard logger
logger = logging.getLogger("SmartSupportAgent")
logger.setLevel(logging.INFO)

# Ensure console handler is configured with standard stream
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setLevel(logging.INFO)
    formatter = logging.Formatter("%(message)s")
    handler.setFormatter(formatter)
    logger.addHandler(handler)


# ---------------------------------------------------------------------------
# PII Scrubbing Rules (Regex)
# ---------------------------------------------------------------------------

# Credit card numbers (Visa, MasterCard, Amex, Discover, etc. 13-16 digits with spaces/dashes)
RE_CREDIT_CARD = re.compile(
    r"\b(?:\d[ -]*?){13,16}\b"
)

# Email addresses
RE_EMAIL = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"
)

# Phone numbers (US and international formats)
RE_PHONE = re.compile(
    r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b"
)

# API keys and bearer tokens
RE_BEARER_TOKEN = re.compile(
    r"(?i)\b(bearer\s+[A-Za-z0-9\-_\.=]+|AIza[0-9A-Za-z\-_]{35}|key-[a-zA-Z0-9]{24,})\b"
)

# Social Security Numbers (SSN)
RE_SSN = re.compile(
    r"\b\d{3}-\d{2}-\d{4}\b"
)


def mask_email(email_str: str) -> str:
    """Mask email preserving first and last char of username and domain."""
    try:
        user, domain = email_str.split("@", 1)
        if len(user) <= 2:
            masked_user = user[0] + "***"
        else:
            masked_user = user[0] + "***" + user[-1]
        return f"{masked_user}@{domain}"
    except Exception:
        return "[EMAIL_REDACTED]"


def sanitize_pii(text: Any) -> Any:
    """Recursively traverses text or dictionary structures and redacts sensitive PII.

    Args:
        text: String, Dict, List, or primitive to sanitize.

    Returns:
        Sanitized version with PII replaced by safe placeholder tokens.
    """
    if isinstance(text, str):
        sanitized = text
        # Redact Credit Cards
        sanitized = RE_CREDIT_CARD.sub("[CREDIT_CARD_REDACTED]", sanitized)
        # Redact SSN
        sanitized = RE_SSN.sub("[SSN_REDACTED]", sanitized)
        # Redact API keys / tokens
        sanitized = RE_BEARER_TOKEN.sub("[AUTH_TOKEN_REDACTED]", sanitized)
        # Redact Phone Numbers
        sanitized = RE_PHONE.sub("[PHONE_REDACTED]", sanitized)
        # Mask Emails
        sanitized = RE_EMAIL.sub(lambda m: mask_email(m.group(0)), sanitized)
        return sanitized

    elif isinstance(text, dict):
        return {k: sanitize_pii(v) for k, v in text.items()}

    elif isinstance(text, list):
        return [sanitize_pii(item) for item in text]

    return text


# ---------------------------------------------------------------------------
# Structured JSON Telemetry Logger
# ---------------------------------------------------------------------------

def log_event(
    event_type: str,
    message: str,
    severity: str = "INFO",
    session_id: Optional[str] = None,
    user_id: Optional[str] = None,
    intent: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Emits a structured, sanitized JSON log record for telemetry and audit compliance.

    Args:
        event_type: Event category (e.g. 'TOOL_CALL', 'HITL_PAUSE', 'REFUND_AUDIT').
        message: Human-readable description or agent turn text.
        severity: Log severity ('INFO', 'WARNING', 'ERROR', 'AUDIT').
        session_id: Unique conversation session identifier.
        user_id: User / Customer ID.
        intent: Detected user intent.
        metadata: Extra structured context dictionary.

    Returns:
        The sanitized log payload dictionary that was printed to stdout.
    """
    sanitized_message = sanitize_pii(message)
    sanitized_metadata = sanitize_pii(metadata or {})
    sanitized_intent = sanitize_pii(intent) if intent else None

    log_payload: Dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "service": "SmartSupportAgent",
        "severity": severity.upper(),
        "event_type": event_type.upper(),
        "message": sanitized_message,
        "session_id": session_id or "default-session",
        "user_id": user_id or "anonymous-user",
    }

    if sanitized_intent:
        log_payload["intent"] = sanitized_intent

    if sanitized_metadata:
        log_payload["metadata"] = sanitized_metadata

    json_str = json.dumps(log_payload)
    if severity.upper() == "ERROR":
        logger.error(json_str)
    elif severity.upper() == "WARNING":
        logger.warning(json_str)
    else:
        logger.info(json_str)

    return log_payload
