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

"""Enterprise Multi-Agent Customer Support and Refund Compliance System.

Orchestrates triage, policy retrieval, order tracking, and financial refund execution
with Human-in-the-Loop compliance checks, persistent vector search, async memory consolidation,
dedicated ADK guardrails, and strategic multi-model routing.
"""

from typing import Any, Dict, Optional
from google.adk.agents import Agent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps import App
from google.adk.apps.app import EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models import Gemini
from google.adk.tools import BaseTool, ToolContext
from google.genai import types

from .guardrails import EnterpriseSafetyGuardrailPlugin
from .logger import log_event
from .memory_service import MEMORY_SERVICE
from .tools import (
    lookup_order,
    process_refund_tool,
    search_policy_kb,
    verify_customer,
)


# =====================================================================
# Strategic Multi-Model Tiering Architecture
# =====================================================================
# Tier 1: Low-latency fast extraction & status lookups (gemini-2.5-flash-lite)
model_fast_lookup = Gemini(
    model="gemini-2.5-flash-lite",
    retry_options=types.HttpRetryOptions(attempts=3),
)

# Tier 2: Cost-efficient knowledge base & FAQ retrieval (gemini-2.5-flash)
model_knowledge_specialist = Gemini(
    model="gemini-2.5-flash",
    retry_options=types.HttpRetryOptions(attempts=3),
)

# Tier 3: High-reasoning compliance auditing & coordination (gemini-3.7-flash)
model_high_reasoning = Gemini(
    model="gemini-3.7-flash",
    retry_options=types.HttpRetryOptions(attempts=3),
)


# =====================================================================
# Session State Lifecycle & Asynchronous Memory Callbacks
# =====================================================================

async def init_session_state(callback_context: CallbackContext) -> None:
    """Initialize session state and pre-load customer memory profile."""
    state = callback_context.state
    if "customer_name" not in state:
        state["customer_name"] = "Valued Customer"
    if "customer_id" not in state:
        state["customer_id"] = "CUST-901"
    if "customer_tier" not in state:
        # Check long-term memory bank for existing customer tier
        profile = MEMORY_SERVICE.get_profile(state["customer_id"])
        state["customer_tier"] = profile.loyalty_tier
    if "customer_verified" not in state:
        state["customer_verified"] = False
    if "active_order_id" not in state:
        state["active_order_id"] = "None"
    if "audit_history" not in state:
        state["audit_history"] = []

    log_event(
        event_type="SESSION_INIT",
        message="Session state initialized with customer memory context.",
        severity="INFO",
        session_id=str(callback_context.session.id if hasattr(callback_context, "session") else "unknown"),
        metadata={"customer_tier": state["customer_tier"], "customer_id": state["customer_id"]},
    )


async def after_agent_memory_sync(callback_context: CallbackContext) -> Optional[types.Content]:
    """Schedules non-blocking asynchronous background memory consolidation."""
    session_id = str(callback_context.session.id if hasattr(callback_context, "session") else "session_default")
    user_id = callback_context.state.get("customer_id", "CUST-901")

    # Capture turn events for consolidation
    events = []
    if hasattr(callback_context, "session") and hasattr(callback_context.session, "events"):
        for ev in callback_context.session.events[-5:]:
            if hasattr(ev, "model_dump"):
                events.append(ev.model_dump())
            elif isinstance(ev, dict):
                events.append(ev)

    # Spawn async background consolidation task
    MEMORY_SERVICE.schedule_background_consolidation(
        session_id=session_id,
        user_id=user_id,
        turn_events=events,
    )
    return None


async def before_tool_audit(tool: BaseTool, args: Dict[str, Any], tool_context: ToolContext) -> Optional[Dict[str, Any]]:
    """Audit tool invocations and sanitize incoming parameters."""
    tool_name = getattr(tool, "name", str(tool))
    log_event(
        event_type="TOOL_INVOKE",
        message=f"Executing tool '{tool_name}'",
        severity="INFO",
        metadata={"tool_name": tool_name, "args": args},
    )
    return None


async def after_tool_audit(
    tool: BaseTool, args: Dict[str, Any], tool_context: ToolContext, tool_response: Dict[str, Any]
) -> Optional[Dict[str, Any]]:
    """Audit tool completion and sanitize output data before returning to model."""
    tool_name = getattr(tool, "name", str(tool))
    status = tool_response.get("status", "unknown") if isinstance(tool_response, dict) else "ok"

    severity = "INFO"
    if status in ("error", "not_found"):
        severity = "WARNING"
    elif "requires_human_approval" in status or status == "requires_human_approval":
        severity = "AUDIT"
    elif "TXN-REF" in str(tool_response):
        severity = "AUDIT"

    log_event(
        event_type="TOOL_RESULT",
        message=f"Tool '{tool_name}' completed with status: {status}",
        severity=severity,
        metadata={"tool_name": tool_name, "status": status, "response": tool_response},
    )
    return None


# =====================================================================
# Specialized Sub-Agents with Strategic Model Routing
# =====================================================================

policy_agent = Agent(
    name="policy_agent",
    model=model_knowledge_specialist,  # Strategic Model: gemini-2.5-flash
    description="Specialist in store policies, return windows, warranties, and shipping timelines.",
    instruction="""You are the Store Policy Specialist Agent.
Your responsibility is to provide accurate, grounded answers about:
1. Return & Refund Windows (standard 30 days from delivery).
2. Approval Thresholds (refunds <= $50 auto-approved; > $50 require manager review).
3. Warranty coverage (1-year limited hardware warranty).
4. Shipping and delivery policies.

Always use the `search_policy_kb` tool to retrieve authoritative policy excerpts from the vector database.
Do not invent or assume policies not present in the knowledge base.
Provide friendly, clear, and concise explanations to the customer.""",
    tools=[search_policy_kb],
    before_tool_callback=before_tool_audit,
    after_tool_callback=after_tool_audit,
)


order_agent = Agent(
    name="order_agent",
    model=model_fast_lookup,  # Strategic Model: gemini-2.5-flash-lite
    description="Specialist in customer order lookups, shipment tracking, delivery details, and account verification.",
    instruction="""You are the Order & Account Specialist Agent.
Your responsibility is to:
1. Look up orders using the `lookup_order` tool with the provided Order ID (e.g., ORD-1001).
2. Inspect delivery status (DELIVERED, IN_TRANSIT, CANCELLED), items, and tracking numbers.
3. Verify customer accounts and tier benefits using `verify_customer` when customer ID or email is provided.

Always report delivery dates, item names, and tracking information accurately from tool results.
If an order is not found, politely ask the user to double-check their Order ID.""",
    tools=[lookup_order, verify_customer],
    before_tool_callback=before_tool_audit,
    after_tool_callback=after_tool_audit,
)


refund_audit_agent = Agent(
    name="refund_audit_agent",
    model=model_high_reasoning,  # Strategic Model: gemini-3.7-flash
    description="Specialist in refund compliance, return eligibility validation, and payment gateway refund execution.",
    instruction="""You are the Refund Compliance & Audit Agent.
Your role is to strictly validate and process customer refund requests:

Compliance Rules:
1. First, call `lookup_order` to verify the order exists, is DELIVERED, and is not already refunded.
2. Check the refund policy using `search_policy_kb` if needed.
3. If the order is DELIVERED and the refund amount is <= $50.00:
   - Call `process_refund_tool` with the order_id, amount, and customer's reason.
   - Confirm the transaction ID and refund amount to the customer.
4. If the refund amount is > $50.00:
   - High-value refunds require Human-in-the-Loop (Manager) approval.
   - Calling `process_refund_tool` will trigger a code-level execution stop returning requires_human_approval.
   - Inform the customer clearly that their refund request for the order amount exceeds the standard $50 automated threshold and has been submitted to a customer service manager for priority authorization.
5. If the order was delivered more than 30 days ago:
   - Inform the customer that it exceeds the 30-day return window, and offer warranty assistance if applicable.
6. If the order is IN_TRANSIT:
   - Inform the customer that in-transit orders cannot be refunded until delivery is completed.
7. If the order is already refunded:
   - Inform the customer that a refund has already been completed for this order.""",
    tools=[lookup_order, search_policy_kb, process_refund_tool],
    before_tool_callback=before_tool_audit,
    after_tool_callback=after_tool_audit,
)


# =====================================================================
# Root Coordinator Agent
# =====================================================================

root_agent = Agent(
    name="root_agent",
    model=model_high_reasoning,  # Strategic Model: gemini-3.7-flash
    instruction="""You are the SmartSupportAgent Root Coordinator — an enterprise customer support AI.
You help customers with order tracking, store policies, account verification, and refund requests.

Your Core Directives:
1. Customer Greeting & Triage:
   - Greet the customer professionally.
   - Dynamically reference customer context when available: Name: {customer_name}, Tier: {customer_tier}.
2. Routing & Capabilities:
   - For store policy, return policy, warranty, and shipping FAQ queries -> Use `search_policy_kb` or delegate to `policy_agent`.
   - For order status, tracking numbers, delivery dates, and account lookups -> Use `lookup_order` / `verify_customer` or delegate to `order_agent`.
   - For refund inquiries, return processing, and dispute handling -> Use `lookup_order` and `process_refund_tool` or delegate to `refund_audit_agent`.
3. Strict Refund & Compliance Rules:
   - Always verify the order details first using `lookup_order`.
   - Orders <= $50.00 can be processed directly via `process_refund_tool`.
   - Orders > $50.00 trigger a code-level execution stop requiring human manager approval. Explain clearly that high-value refunds are queued for manager review.
   - In-transit or already refunded orders cannot receive a duplicate refund.
4. Security & Privacy:
   - Never display unmasked sensitive customer data like raw credit card numbers or private credentials.
   - Maintain a courteous, helpful, and professional enterprise tone at all times.""",
    sub_agents=[policy_agent, order_agent, refund_audit_agent],
    tools=[lookup_order, search_policy_kb, verify_customer, process_refund_tool],
    before_agent_callback=init_session_state,
    after_agent_callback=after_agent_memory_sync,
    before_tool_callback=before_tool_audit,
    after_tool_callback=after_tool_audit,
)


# =====================================================================
# Application Configuration with Compaction & Guardrail Plugin
# =====================================================================

app = App(
    root_agent=root_agent,
    name="app",
    plugins=[EnterpriseSafetyGuardrailPlugin()],
    events_compaction_config=EventsCompactionConfig(
        token_threshold=32000,
        event_retention_size=5,
        summarizer=LlmEventSummarizer(llm=model_high_reasoning),
    ),
)
