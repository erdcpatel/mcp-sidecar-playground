# Architecture Deep Dive

## 1. Interactive Architecture Explorer (Click Nodes & Trace Flows)

Explore every component, click any node to inspect its **role, capabilities, and GitHub source files**, or switch between **LangGraph DoD**, **3-Server Self-Healing + HITL**, and **Raw Host** flows:

<p><a href="/mcp-sidecar-playground/architecture-explorer.html" target="_blank" rel="noopener"><strong>Open Fullscreen Interactive Explorer ↗</strong></a></p>

<iframe src="/mcp-sidecar-playground/architecture-explorer.html" title="Interactive Architecture Explorer" style="width:100%;height:620px;border:1px solid #334155;border-radius:12px;background:#020617;"></iframe>

## 2. System Architecture Diagram (Static Reference)

```mermaid
flowchart TB
    subgraph Client["1. Browser (React + Vite + TypeScript)"]
        Chat["AI Chat Window (Markdown, Mermaid SVG, HITL Approval Card)"]
        Lab["MCP Lab (Live Trace, Capabilities, Risk Data Pipeline)"]
    end

    subgraph Agent["2. Agent Orchestrator (agent_orchestrator/)"]
        LG["LangGraph StateGraph (Skills + Knowledge + interrupt())"]
        DA["DeepAgent Harness (create_deep_agent)"]
        Raw["Raw MCP Host Baseline (backend/app/host/mcp_host.py)"]
    end

    subgraph Sidecar["3. FastMCP Sidecars (mcp_server/)"]
        Risk["risk-batch-mcp (9 Tools, 3 Resources, 2 Prompts)"]
        Infra["infra-ops-mcp (3 Tools: locks & tickets)"]
        Mkt["market-data-mcp (2 Tools: feed health)"]
    end

    subgraph Backend["4. FastAPI App (:8000)"]
        Gateway["SSE Chat & Approval Gateway (/api/v1/chat/*)"]
        Domain["Domain REST API (/api/v1/batches, /trades, /summary)"]
    end

    LLM["Ollama Local LLM (:11434/v1 - qwen3:8b)"]
    DB[("SQLite (data/risk_batches.db)")]

    Chat <-->|"SSE tokens, trace, approval_required"| Gateway
    Lab <-->|"REST"| Domain
    Gateway --> LG
    Gateway --> DA
    Gateway --> Raw
    LG <-->|"ChatOpenAI"| LLM
    DA <-->|"ChatOpenAI"| LLM
    Raw <-->|"AsyncOpenAI"| LLM
    LG <-->|"langchain-mcp-adapters"| Sidecar
    DA <-->|"langchain-mcp-adapters"| Sidecar
    Raw <-->|"mcp ClientSession"| Sidecar
    Risk -->|"httpx REST"| Domain
    Domain <-->|"SQLAlchemy async"| DB
```

## 3. Core Components

| Component | Role | Port / Transport |
| :--- | :--- | :--- |
| **React UI** (`frontend/`) | Chat interface, Mermaid SVG renderer, HITL approval card, Live Trace & Data Explorer | `:5173` (dev) or served at `:8000` |
| **Agent Orchestrator** (`agent_orchestrator/`) | Routes intent, loads SOP `skills/*.md`, retrieves local `knowledge.py`, runs LangGraph/DeepAgents, enforces HITL `interrupt()` | In-process via `/api/v1/chat/*` |
| **FastMCP Sidecars** (`mcp_server/`) | **3 MCP servers** (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`): **14 Tools**, 3 Resources, 2 Prompts | `stdio` or `:8001/mcp` (`streamable-http`) |
| **FastAPI Domain API** (`backend/app/routers/`) | Source-of-truth REST API for risk batches, steps, trades, DoD diffs, and re-runs | `:8000` (`/api/v1/...`) |
| **Ollama (`qwen3:8b`)** | 100% local LLM reasoning & tool-call selection | `:11434/v1` |
| **SQLite** (`data/risk_batches.db`) | Persistent relational store for 30 business days of risk batch runs (`123` runs, `4,913` trade rows) | Local file |

## 4. Why Separate Domain API, FastMCP, and Agent Orchestrator?

1. **FastAPI Domain API** owns the database, business validation, and REST contracts (`/api/v1/...`). It knows nothing about LLMs, prompts, or agents.
2. **FastMCP** acts as an **AI-friendly capability sidecar**:
   - Wraps FastAPI endpoints (e.g., `list_batch_runs`) and adds MCP-native analytics (`compare_batch_dod`, `diagnose_stuck_or_failed_batches`, `get_batch_workflow_diagram`, `risk://failure-codes`, and prompts).
3. **The Agent Orchestrator** sits between the UI and MCP. Swapping `LangGraph`, `DeepAgents`, or `Raw Host` changes *how* the agent plans, loads skills, and asks for human approval—without touching FastAPI or FastMCP.

## 5. Data Model & Versioning

```mermaid
erDiagram
    BATCH_DEFINITIONS ||--o{ BATCH_RUNS : "runs daily as"
    BATCH_RUNS ||--o{ BATCH_STEPS : "executes 6 steps"
    BATCH_RUNS ||--o{ TRADE_EXECUTIONS : "processes"
    BATCH_STEPS ||--o{ TRADE_EXECUTIONS : "attributed to"

    BATCH_DEFINITIONS {
        string batch_name PK
        string product_line
        int sla_minutes
    }
    BATCH_RUNS {
        string batch_run_id PK
        string batch_name FK
        date business_date
        int run_version
        string status
        int duration_sec
    }
    BATCH_STEPS {
        string step_id PK
        string batch_run_id FK
        int step_order
        string step_name
        string status
        int duration_sec
        string error_code
    }
    TRADE_EXECUTIONS {
        string execution_id PK
        string batch_run_id FK
        string step_id FK
        string trade_id
        int attempt_version
        string rerun_trigger
        string status
        string failure_reason
    }
```

- **`batch_definitions`**: Constant daily batch definitions (`EOD_VAR_CALC`, `EOD_GREEKS_RISK`, `INTRADAY_CREDIT_EXP`, `STRESS_TEST_CCAR`) with product line and SLA minutes.
- **`batch_runs`**: One row per execution (`batch_run_id` changes daily; `batch_name` stays constant; `run_version` increments on full batch re-runs).
- **`batch_steps`**: 6 ordered sub-steps per batch run (`MARKET_DATA_LOAD` -> `POSITION_SNAPSHOT` -> `CURVE_CALIBRATION` -> `PRICING_VALUATION` -> `VAR_AGGREGATION` -> `REPORT_PUBLISH`), each with timing and trade counts.
- **`trade_executions`**: Trade-level outcomes tied to a `batch_run_id` and `step_id`. Supports **trade-level re-runs with versioning** (`attempt_version = 1, 2, ...` and `rerun_of_execution_id`).

> For deeper walkthroughs, see [agent-architecture.md](agent-architecture.md), [request-lifecycle.md](request-lifecycle.md), and [repo-map.md](repo-map.md).
