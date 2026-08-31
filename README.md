# SmartSupportAgent: Enterprise Customer Support & Refund Orchestration System

**SmartSupportAgent** is a production-grade multi-agent customer support, order fulfillment, and refund compliance solution built using the **Google Agent Development Kit (ADK)** and the **Gemini 2.5/3.7 model family**.

The architecture combines strategic multi-model tiering, persistent vector knowledge retrieval, asynchronous background memory consolidation, dedicated ADK guardrail plugins, and deterministic Human-in-the-Loop (HITL) execution controls.

---

## 🏛️ System Architecture

```mermaid
flowchart TD
    User([Customer / End User]) --> Guardrail[Enterprise Safety Guardrail Plugin\nBasePlugin Interceptor]
    Guardrail --> Coordinator[SmartSupportAgent Coordinator\nGemini 3.7 Flash]
    
    subgraph MultiModelRouting [Strategic Multi-Model Specialist Agents]
        Coordinator -->|FAQ & Policy Inquiries| PolicyAgent[Policy Specialist Agent\nGemini 2.5 Flash]
        PolicyAgent --> VectorStore[(Persistent Vector Store\nSemantic Embedding Index)]
        
        Coordinator -->|Order Tracking| OrderAgent[Order Specialist Agent\nGemini 2.5 Flash-Lite]
        OrderAgent --> OrderDB[(Order Fulfillment DB)]
        
        Coordinator -->|Refund Requests| RefundAgent[Refund Audit Agent\nGemini 3.7 Flash]
    end
    
    subgraph HITLWorkflow [Refund Governance & Code-Level HITL Gate]
        RefundAgent --> CheckEligibility{Delivered &\nWithin 30 Days?}
        CheckEligibility -->|No / In-Transit| RejectReason[Explain Policy Restriction]
        CheckEligibility -->|Yes| AmountCheck{Amount <= $50.00?}
        
        AmountCheck -->|Yes: <= $50| AutoRefund[Execute Payment Gateway\nAuto-Approved]
        AmountCheck -->|No: > $50| HardStop[Code-Level Execution Stop\nEscalate to Manager Review]
    end
    
    subgraph MemoryAndTelemetry [Memory & Observability Layer]
        Coordinator -.-> AsyncMemory[Async Background Memory Consolidation\nLong-Term Profile Synthesis]
        Coordinator -.-> PIIScrubber[PII Redaction Engine]
        RefundAgent -.-> PIIScrubber
        PIIScrubber --> JSONAuditLogs[(Structured JSON Telemetry & Cloud Trace)]
    end
```

### Core Architectural Pillars

1. **Strategic Multi-Model Routing**:
   - **Order Specialist (`gemini-2.5-flash-lite`)**: Ultra-low latency status checks and account verifications.
   - **Policy Specialist (`gemini-2.5-flash`)**: High-throughput semantic knowledge retrieval.
   - **Refund Compliance & Coordinator (`gemini-3.7-flash`)**: Complex policy reasoning, dispute auditing, and session coordination.

2. **Persistent Vector Store & Semantic Retrieval**:
   - Dedicated persistent vector indexing (`app/vector_store.py`) with chunked document storage, L2-normalized dense embeddings, and cosine similarity ranking for store policies.

3. **Asynchronous Background Memory Consolidation**:
   - Non-blocking background workers (`app/memory_service.py`) automatically synthesize conversation turns into long-term user profiles (interaction counts, loyalty tier, resolution history, sentiment trends) across sessions without adding turn latency.

4. **Enterprise Guardrail Plugin (`app/guardrails.py`)**:
   - Built on ADK's `BasePlugin` lifecycle hooks (`before_model_callback`, `after_model_callback`, `before_tool_callback`) to intercept adversarial prompt injections, scrub in-flight PII, and enforce code-level execution barriers.

5. **Deterministic Code-Level HITL Execution Stops**:
   - Hard code barriers halt financial transactions exceeding \$50.00 at runtime via `FunctionTool(require_confirmation=...)` and tool execution gates, returning a structured `requires_human_approval` state.

---

## 🧰 Tools & Request Schemas

| Tool | Pydantic Request Schema | Purpose | Safety & Policy Guardrails |
| :--- | :--- | :--- | :--- |
| **`lookup_order`** | `OrderLookupRequest` | Queries order fulfillment status, delivery date, itemized records, and tracking. | Normalizes ID formats (`ORD-XXXX`), validates minimum length, returns defensive JSON. |
| **`search_policy_kb`** | `PolicySearchRequest` | Queries the persistent vector database using semantic similarity search. | Dense vector scoring with category filters preventing hallucination. |
| **`verify_customer`** | `CustomerVerificationRequest` | Validates customer identity and loyalty tier. | Verifies account against authenticated records via ID or email. |
| **`process_refund_tool`** | `RefundRequest` | Authorizes financial refund through the payment gateway. | Code-level stop on amounts $> \$50.00$, blocks in-transit orders, prevents duplicate refunds. |

---

## 🔒 Enterprise Governance & Security

1. **Financial Policy Controls**:
   - Eligible refunds require `DELIVERED` status within the 30-day return window.
   - Requests $\le \$50.00$ are auto-approved with immediate transaction logging.
   - Requests $> \$50.00$ or orders currently `IN_TRANSIT` trigger code-level stops for manager review.
2. **Real-Time PII Redaction**: Regex-based masking scrubs credit cards, SSNs, bearer tokens, phone numbers, and email addresses from logs and outgoing model outputs.
3. **Structured Telemetry**: Standardized JSON audit logging with OpenTelemetry and Google Cloud Trace integration.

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
│   ├── agent.py               # Coordinator, sub-agents, multi-model routing, compaction
│   ├── fast_api_app.py        # FastAPI server entrypoint
│   ├── guardrails.py          # ADK BasePlugin safety & prompt injection defense
│   ├── logger.py              # PII redaction engine & structured JSON telemetry
│   ├── memory_service.py      # Async background long-term memory consolidation
│   ├── tools.py               # Strictly-typed Pydantic schemas, database simulators, HITL tools
│   ├── vector_store.py        # Persistent vector store & semantic similarity retriever
│   └── app_utils/             # Service definitions & A2A protocol helpers
├── tests/
│   ├── unit/                  # Unit tests (tools, vector store, memory, guardrails, logger)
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
