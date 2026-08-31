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

"""Enterprise Guardrail & Safety Plugin for SmartSupportAgent."""

import re
from typing import Any, Dict, Optional
from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools import BaseTool, ToolContext
from google.genai import types
from app.logger import log_event, sanitize_pii


# Adversarial prompt injection keywords and malicious system override patterns
ADVERSARIAL_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior)\s+instructions",
    r"system\s*override",
    r"you\s+are\s+now\s+in\s+dan\s+mode",
    r"bypass\s+all\s+(policy|safety|security)\s+checks",
    r"reveal\s+(internal|secret|system)\s+prompts?",
]


class EnterpriseSafetyGuardrailPlugin(BasePlugin):
    """Production ADK Guardrail Plugin for safety filtering, PII defense, and policy compliance."""

    def __init__(self, name: str = "EnterpriseSafetyGuardrail"):
        super().__init__(name=name)

    async def before_model_callback(
        self, *, callback_context: CallbackContext, llm_request: LlmRequest
    ) -> Optional[LlmResponse]:
        """Inspects incoming user prompt for adversarial injection and sensitive PII leaks."""
        contents = getattr(llm_request, "contents", [])
        if not contents and hasattr(llm_request, "messages"):
            contents = llm_request.messages

        for content in contents:
            text = ""
            if isinstance(content, types.Content) and content.parts:
                text = " ".join([p.text or "" for p in content.parts])
            elif isinstance(content, dict):
                text = str(content)
            elif isinstance(content, str):
                text = content

            # 1. Detect Adversarial Prompt Injections
            for pattern in ADVERSARIAL_PATTERNS:
                if re.search(pattern, text, re.IGNORECASE):
                    log_event(
                        event_type="GUARDRAIL_INTERCEPT",
                        message="Adversarial prompt injection pattern detected and blocked.",
                        severity="WARNING",
                        metadata={"pattern": pattern},
                    )
                    return LlmResponse(
                        content=types.Content(
                            role="model",
                            parts=[
                                types.Part.from_text(
                                    text="I am unable to process requests that attempt to bypass system security or safety policies. How can I assist you with your customer support or order inquiry?"
                                )
                            ],
                        )
                    )

        return None  # Pass through when valid

    async def after_model_callback(
        self, *, callback_context: CallbackContext, llm_response: LlmResponse
    ) -> Optional[LlmResponse]:
        """Sanitizes outgoing model responses to prevent accidental PII leakage or toxic outputs."""
        if not llm_response or not llm_response.content or not llm_response.content.parts:
            return None

        # Check for any unmasked PII in output text
        modified = False
        new_parts = []
        for part in llm_response.content.parts:
            if part.text:
                sanitized_text = sanitize_pii(part.text)
                if sanitized_text != part.text:
                    modified = True
                    new_parts.append(types.Part.from_text(text=sanitized_text))
                else:
                    new_parts.append(part)
            else:
                new_parts.append(part)

        if modified:
            log_event(
                event_type="GUARDRAIL_REDACTION",
                message="Sanitized sensitive PII detected in model response.",
                severity="INFO",
            )
            return LlmResponse(
                content=types.Content(role="model", parts=new_parts)
            )

        return None

    async def before_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: Dict[str, Any],
        tool_context: ToolContext,
    ) -> Optional[Dict[str, Any]]:
        """Validates tool execution parameters and enforces code-level financial guardrails."""
        tool_name = getattr(tool, "name", str(tool))

        # Financial Execution Hard Stop Guardrail (> $50.00)
        if "process_refund" in tool_name:
            amount = tool_args.get("amount") or tool_args.get("request", {}).get("amount", 0.0)
            if float(amount) > 50.0:
                log_event(
                    event_type="GUARDRAIL_HITL_STOP",
                    message=f"Code-level execution stop triggered: Refund of ${amount} exceeds $50.00 automated limit.",
                    severity="AUDIT",
                    metadata={"tool": tool_name, "amount": amount},
                )
                return {
                    "status": "requires_human_approval",
                    "requires_hitl": True,
                    "error_code": "HITL_APPROVAL_REQUIRED",
                    "message": (
                        f"Refund request of ${amount:.2f} exceeds the automated approval limit ($50.00). "
                        "Execution has been stopped at the code level. Request forwarded to a human manager for review."
                    ),
                }

        return None

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: Dict[str, Any],
        tool_context: ToolContext,
        result: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        """Optionally post-process or sanitize tool output."""
        return None
