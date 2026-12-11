# MCP Sidecar Playground

A 100% local, hands-on learning playground for the **Model Context Protocol (MCP)** using **FastMCP**, **FastAPI**, **Ollama (`qwen3:8b`)**, and a **React** chat + protocol-inspector UI.

The playground is modeled around a **Daily Batch Finance Risk Calculations** domain so you can experiment with realistic multi-step investigations, Day-over-Day (DoD) comparisons, stuck-batch diagnostics, and versioned trade re-runs.

## Architecture Overview

```mermaid
flowchart LR
    UI["React Chat & MCP Lab UI"] <-->|"SSE (Tokens, Traces, Approvals)"| AGENT["Agent Orchestrator (LangGraph / DeepAgents + Skills + Knowledge)"]
    AGENT <-->|"ChatOpenAI"| LLM["Ollama (qwen3:8b)"]
    AGENT <-->|"MultiServerMCPClient (stdio / HTTP)"| MCP["3 FastMCP Servers (risk-batch, infra-ops, market-data)"]
    MCP -->|"HTTP REST calls"| API["FastAPI Domain API (/api/v1/...)"]
    API <-->|"SQLAlchemy async"| DB[("SQLite (data/risk_batches.db)")]
```

## Screenshots

### 1. LangGraph DoD Analysis + Live MCP & Skill/Knowledge Trace
![LangGraph DoD Analysis and Live Trace](docs/images/01-langgraph-dod-analysis.png)

### 2. Batch Workflow Mermaid Diagram + 6-Step Pipeline Inspector
![Batch Workflow Mermaid Diagram and Risk Data Pipeline](docs/images/02-workflow-diagram-and-pipeline.png)

### 3. Human-in-the-Loop Approval Gate (LangGraph Interrupt)
![Human-in-the-Loop Approval Gate](docs/images/03-hitl-approval-gate.png)

## Project Layout

- `agent_orchestrator/` — LangGraph workflow orchestrator, DeepAgents harness, domain `skills/*.md`, and local `knowledge.py` (sits between UI and MCP).
- `backend/` — FastAPI Domain REST API, SQLAlchemy async models, deterministic seed data, and SSE chat gateway.
- `mcp_server/` — Three FastMCP sidecars (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`) exposing **14 Tools**, **3 Resources**, and **2 Prompts** over `stdio` or `streamable-http`.
- `frontend/` — React + Vite + TypeScript chat window, Mermaid workflow renderer, HITL approval card, and Live MCP Inspector.
- `docs/` — Deep-dive guides on [repo map](docs/repo-map.md), [agent architecture](docs/agent-architecture.md), [multi-server self-healing](docs/usecase-multi-server-self-healing.md), [DoD regression](docs/usecase-dod-regression.md), [trade version re-runs](docs/usecase-trade-version-rerun.md), [architecture](docs/architecture.md), [MCP concepts](docs/mcp-concepts.md), [request lifecycle](docs/request-lifecycle.md), [supported queries](docs/supported-queries.md), and [demo guide](docs/demo-guide.md).
- `.antigravity/skills/` — Repo-local agent skills for adding MCP experiments and seeding new risk scenarios.
- `tests/` — Pytest suite for API, seed data, and MCP behavior.

## Quickstart (Fresh Clone Setup)

**Prerequisites**: Python 3.11+, Node.js 18+, and [Ollama](https://ollama.com/).

```bash
# 1. Create a virtual environment and install Python dependencies
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # or: pip install -e ".[dev]"

# 2. (Optional) Copy .env.example to .env if you want to customize ports/models
cp .env.example .env

# 3. Start Ollama and pull the local model
ollama serve &
ollama pull qwen3:8b

# 4. Seed the SQLite database (30 business days: 123 runs, 4,913 trade rows)
python -m backend.scripts.seed_db

# 5. Install frontend dependencies and build the React UI
cd frontend && npm install && npm run build && cd ..

# 6. Run the app (serves React UI + FastAPI Domain API + Agent Orchestrator)
uvicorn backend.app.main:app --port 8000
```

Open **http://localhost:8000** for the AI Chat + Live MCP Lab UI, or **http://localhost:8000/docs** for the FastAPI Swagger UI.

### Optional: Verify Components Standalone

```bash
# Run the full pytest suite
pytest -v

# Test the FastMCP server directly over stdio (requires FastAPI running on :8000)
python -m mcp_server.verify_mcp

# Run FastMCP over Streamable HTTP on :8001/mcp (for testing HTTP transport in the UI)
python -m mcp_server.server --transport streamable-http
```

## Roadmap

- [x] **Phase 0**: Repo structure, documentation, and agent skills
- [x] **Phase 1**: SQLite risk-batch schema, deterministic seed generator, and FastAPI REST API
- [x] **Phase 2**: Multi-Server FastMCP (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`: **14** Tools, **3** Resources, **2** Prompts)
- [x] **Phase 3**: Agent Orchestrator (`LangGraph` + `DeepAgents` + `Skills` + `Knowledge` + HITL `interrupt()`)
- [x] **Phase 4**: React Chat Window, Mermaid Workflow Renderer, HITL Approval Card & Live Trace Inspector
- [ ] **Phase 5**: Advanced MCP experiments (live progress bar streaming, semantic RAG, multi-server MCP)
