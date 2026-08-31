# SmartSupportAgent: Enterprise Customer Support & Refund Orchestration System

**SmartSupportAgent** is a multi-agent customer support, order management, and refund compliance solution built using the **Google Agent Development Kit (ADK)** and **Gemini 3.7 Flash**.

The system automates frontline customer interactions, order fulfillment lookups, policy enforcement, and financial refund approvals with built-in security, real-time PII redaction, and Human-in-the-Loop (HITL) governance.

---

## 🏛️ Architecture & Orchestration

SmartSupportAgent uses a hierarchical coordinator-specialist agent pattern:

```mermaid
flowchart TD
    User([Customer / End User]) --> Coordinator[SmartSupportAgent Coordinator\nGemini 3.7 Flash]
    
    subgraph SpecialistAgents [Domain Specialist Agents]
        Coordinator -->|Policy & FAQ Inquiries| PolicyAgent[Policy Specialist Agent]
        PolicyAgent --> PolicyKB[(Knowledge Base / Policy Docs)]
        
        Coordinator -->|Order Inquiries| OrderAgent[Order Specialist Agent]
        OrderAgent --> OrderDB[(Order Fulfillment DB)]
        
        Coordinator -->|Refund Requests| RefundAgent[Refund Compliance & Audit Agent]
    end
    
    subgraph RefundPipeline [Refund Governance & HITL Workflow]
        RefundAgent --> CheckEligibility{Delivered &\nWithin 30 Days?}
        CheckEligibility -->|No / In-Transit| RejectReason[Explain Policy Restriction]
        CheckEligibility -->|Yes| AmountCheck{Amount <= $50.00?}
        
        AmountCheck -->|Yes: <= $50| AutoRefund[Execute Payment Gateway\nAuto-Approved]
        AmountCheck -->|No: > $50| HITL[Escalate to Manager Review\nHuman-in-the-Loop]
    end
    
    subgraph ObservabilityLayer [Security & Telemetry Layer]
        Coordinator -.-> PIIScrubber[PII Sanitization Engine]
        RefundAgent -.-> PIIScrubber
        PIIScrubber --> JSONAuditLogs[(Structured JSON Logs / Cloud Trace)]
    end
```

### Core Architecture Highlights
- **Multi-Agent Delegation**: Dynamic routing between triage coordinator and domain specialists (`policy_agent`, `order_agent`, `refund_audit_agent`).
- **Context & Session Memory**: Session state lifecycle hooks (`before_agent_callback`) for user tier personalization (`Standard`, `Gold`, `VIP`) and context persistence.
- **Context Compaction**: Automated event compaction (`EventsCompactionConfig` with `LlmEventSummarizer`) preserving long-turn conversations within token limits.
- **Human-in-the-Loop (HITL) Gate**: Deterministic financial controls enforcing automated approvals ($\le \$50.00$) while routing high-value or out-of-policy requests to manager review.
- **Real-Time PII Masking**: In-flight regex sanitization scrubbing credit card numbers, email addresses, phone numbers, and bearer tokens from logs and traces.

---

## 🧰 Tools & Integrations

| Tool | Input Schema | Purpose | Safety & Policy Guardrails |
| :--- | :--- | :--- | :--- |
| **`lookup_order`** | `OrderLookupRequest` | Queries order fulfillment status, delivery date, itemized records, and tracking. | Normalizes ID inputs, handles missing records safely. |
| **`search_policy_kb`** | `PolicySearchRequest` | Retrieves store return policies, warranty details, and fulfillment timelines. | Semantic matching with grounded fallbacks to prevent hallucination. |
| **`verify_customer`** | `CustomerVerificationRequest` | Validates customer identity and loyalty tier. | Verifies against authenticated records via ID or email. |
| **`process_refund_tool`** | `RefundRequest` | Authorizes financial refund through the payment gateway. | Prevents duplicate refunds, verifies delivery status, checks order limits. |

---

## 🔒 Enterprise Governance & Security

1. **Refund Policy Enforcement**:
   - Items eligible for refund must be marked `DELIVERED` within the last 30 days.
   - Low-risk refunds ($\le \$50.00$) are auto-approved with immediate transaction confirmation.
   - High-value refunds ($> \$50.00$) or items `IN_TRANSIT` trigger policy guidance and manager escalation.
2. **Zero Hardcoded Secrets**: All environment configurations rely on Google Application Default Credentials (ADC) or standard `.env` configuration.
3. **Structured Audit Telemetry**: All agent operations emit structured JSON logs with sanitized payloads for compliance auditing and OpenTelemetry tracing.

---

## 🚀 Getting Started

### Prerequisites
- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) package manager
- Google Cloud Project with Vertex AI enabled (`gcloud auth application-default login`)

### Installation
```bash
# Clone the repository
git clone https://github.com/bhavya-kaushik-google/smart-support-agent.git
cd smart-support-agent

# Install dependencies in virtual environment
uv sync
```

### Running Locally
```bash
# Test queries directly via CLI
agents-cli run "What is your return policy?"
agents-cli run "Where is my order ORD-1001?"
agents-cli run "Please refund $35 for order ORD-1001 because it arrived defective."

# Launch the interactive web playground
agents-cli playground
```

---

## 🧪 Testing & Quality Assurance

### Run Unit and Integration Tests
```bash
uv run pytest tests/unit tests/integration -v
```

### Run Benchmark Evaluation Suite
Execute the automated LLM-as-judge evaluation dataset against enterprise support scenarios:

```bash
agents-cli eval run --dataset tests/eval/datasets/support_eval_dataset.json
```

---

## 📁 Repository Structure

```
smart-support-agent/
├── .github/workflows/
│   └── ci.yml                 # Automated CI test workflow
├── app/
│   ├── __init__.py            # Application exports
│   ├── agent.py               # Coordinator, sub-agents, callbacks, compaction
│   ├── fast_api_app.py        # FastAPI server entrypoint
│   ├── logger.py              # PII redaction engine & structured JSON telemetry
│   ├── tools.py               # Pydantic schemas, database simulators, gateway tools
│   └── app_utils/             # Service definitions & A2A protocol helpers
├── tests/
│   ├── unit/                  # Unit tests for tools, PII logger, and business rules
│   ├── integration/           # Integration tests for streaming and endpoints
│   └── eval/                  # Evaluation dataset & LLM-as-judge config
├── Dockerfile                 # Container image specification
├── pyproject.toml             # Python packaging & dependencies
├── agents-cli-manifest.yaml   # ADK project manifest
└── README.md                  # System overview & operational documentation
```

---

## 📄 License
Apache License 2.0
