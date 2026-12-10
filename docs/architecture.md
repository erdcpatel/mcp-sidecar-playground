# Architecture Deep Dive

## 1. System Architecture

```mermaid
flowchart TB
    subgraph Client["Browser (React + Vite + TypeScript)"]
        Chat["AI Chat Window (Markdown + Mermaid SVG)"]
        Lab["MCP Lab (Live Trace, Capabilities, Risk Data)"]
    end

    subgraph Backend["FastAPI App (:8000)"]
        Host["MCP Host Orchestrator (/api/v1/chat/stream)"]
        Domain["Domain REST API (/api/v1/batches, /trades, /summary)"]
    end

    subgraph Sidecar["FastMCP Server (mcp_server/server.py)"]
        Tools["9 Tools (API-wrapped + Analytical + Workflow)"]
        Res["3 Resources (risk://...)"]
        Prompts["2 Prompts"]
    end

    LLM["Ollama Local LLM (:11434/v1 - qwen3:8b)"]
    DB[("SQLite (data/risk_batches.db)")]

    Chat <-->|"SSE tokens + trace"| Host
    Lab <-->|"REST"| Domain
    Host <-->|"OpenAI tool-calling"| LLM
    Host <-->|"stdio or streamable-http"| Sidecar
    Tools -->|"httpx REST"| Domain
    Domain <-->|"SQLAlchemy async"| DB
```

## 2. Core Components

| Component | Role | Port / Transport |
| :--- | :--- | :--- |
| **React UI** (`frontend/`) | Chat interface + Live MCP Protocol Trace Viewer + Data Explorer | `:5173` (dev) or served at `:8000` |
| **FastAPI Domain API** (`backend/app/routers/`) | Source of truth REST API for risk batches, steps, trades, DoD diffs, and re-runs | `:8000` (`/api/v1/...`) |
| **FastAPI MCP Host** (`backend/app/host/`) | Connects to FastMCP via `mcp` Client SDK, translates tools for Ollama, streams SSE events | `:8000` (`/api/chat/...`) |
| **FastMCP Server** (`mcp_server/`) | Exposes Tools (API-wrapped & native), Resources, and Prompts | `stdio` or `:8001/mcp` (`streamable-http`) |
| **Ollama (`qwen3:8b`)** | Local LLM reasoning & tool-call selection | `:11434/v1` |
| **SQLite** (`data/risk_batches.db`) | Persistent relational store for 14+ business days of risk batch runs | Local file |

## 3. Why Separate FastAPI and FastMCP?

In real-world enterprise architectures, you rarely rewrite your core business APIs from scratch for AI. Instead:
1. **FastAPI** owns the domain database, business validation, and REST contracts (`/api/v1/...`).
2. **FastMCP** acts as an **AI-friendly capability layer** (sidecar):
   - Some tools wrap FastAPI endpoints 1:1 (e.g., `list_batch_runs`).
   - Other tools aggregate multiple REST calls or add MCP-native features (e.g., `compare_batch_dod`, `diagnose_stuck_batch`, `risk://failure-codes` resources, and `investigate_batch_failure` prompts).
3. **The Host (Chat Orchestrator)** bridges the Local LLM and the MCP Server. The LLM *never* talks to SQLite or FastAPI directly—it only sees the tools and resources exposed by the MCP Server.

## 4. Data Model & Versioning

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

> For a step-by-step walkthrough of how a chat query flows through all components, see [request-lifecycle.md](request-lifecycle.md).
