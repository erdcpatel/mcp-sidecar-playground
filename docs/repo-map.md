# Repository Map (Newcomer Guide)

Every folder and file in `mcp-sidecar-playground` has one clear responsibility. Use this map to navigate the codebase quickly.

---

## Top-Level Folders

- **`backend/`** — FastAPI server (Domain REST API + SSE chat gateway).
- **`agent_orchestrator/`** — Agent layer between UI and MCP (LangGraph workflows, DeepAgents, Skills, Knowledge).
- **`mcp_server/`** — Standalone FastMCP sidecar exposing Tools, Resources, and Prompts.
- **`frontend/`** — React + Vite + TypeScript + Tailwind UI (Chat, Live Trace, Capabilities, Risk Data).
- **`docs/`** — Architecture, MCP concepts, request lifecycle, supported queries, and demo guides.
- **`tests/`** — Pytest suite covering REST API, MCP server, Raw Host, and Agent Orchestrator.
- **`.antigravity/skills/`** — Repo-local skills for AI coding assistants extending this repository.

---

## File-by-File Breakdown

### 1. Domain API & Database (`backend/`)
| File | Role |
| :--- | :--- |
| `backend/app/main.py` | FastAPI entrypoint; mounts `/api/v1/*` routers and serves built `frontend/dist` at `/`. |
| `backend/app/database.py` | Async SQLAlchemy engine & `get_db()` dependency (`data/risk_batches.db`). |
| `backend/app/models.py` | ORM tables: `BatchDefinition`, `BatchRun`, `BatchStep`, `TradeExecution`. |
| `backend/app/schemas.py` | Pydantic v2 request/response models. |
| `backend/app/routers/summary.py` | `GET /api/v1/summary` (daily cross-batch metrics) & `/definitions`. |
| `backend/app/routers/batches.py` | `GET /api/v1/batches`, `/compare-dod` (Day-over-Day deltas), `/{id}`, `/{id}/steps`. |
| `backend/app/routers/trades.py` | `GET /api/v1/batches/{id}/trades`, `/trades/{id}/history`, `POST /api/v1/trades/rerun`. |
| `backend/app/routers/chat.py` | SSE gateway (`/api/v1/chat/stream`, `/api/v1/chat/approve`) routing to LangGraph, DeepAgent, or Raw Host. |
| `backend/app/host/mcp_host.py` | Baseline "Raw MCP Host" loop (no LangGraph/Skills) for side-by-side comparison. |
| `backend/scripts/seed_db.py` | Idempotent 30-business-day seed generator (`123` batch runs, `4,913` trade rows). |

### 2. Agent Orchestrator (`agent_orchestrator/`)
| File | Role |
| :--- | :--- |
| `agent_orchestrator/langgraph_agent.py` | `StateGraph` orchestrator using `langchain-mcp-adapters`, Skills, Knowledge, and `interrupt()` approval gate. |
| `agent_orchestrator/deep_agent_runner.py` | Optional `deepagents` harness mode (`create_deep_agent`) connected to the same MCP tools. |
| `agent_orchestrator/knowledge.py` | Local incident post-mortems, SLA policies, and keyword retrieval. |
| `agent_orchestrator/skills/*.md` | Domain SOP playbooks dynamically loaded per query intent. |

### 3. FastMCP Sidecars (`mcp_server/`)
| File | Role |
| :--- | :--- |
| `mcp_server/server.py` | Primary `risk-batch-mcp` server exposing 9 Tools (including `get_batch_workflow_diagram`), 3 Resources, and 2 Prompts. |
| `mcp_server/infra_ops_server.py` | Companion `infra-ops-mcp` server exposing distributed lock inspection/release (`check_grid_lock`, `release_grid_lock`) and incident ticketing (`create_incident_ticket`), persisted to `data/infra_ops_state.json` (reset by `seed_db.py`). |
| `mcp_server/market_data_server.py` | Companion `market-data-mcp` server exposing upstream feed health (`check_market_data_feed`, `list_all_feed_statuses`). |
| `mcp_server/verify_mcp.py` | Standalone CLI script to inspect and test `risk-batch-mcp` over `stdio` without an LLM. |

### 4. Frontend UI (`frontend/src/`)
| File | Role |
| :--- | :--- |
| `frontend/src/App.tsx` | Main split-pane UI: Chat window, Agent/Transport switchers, Approval card, Live Trace, Capabilities, and Risk Data explorer. |
| `frontend/src/MermaidBlock.tsx` | Renders ` ```mermaid ` code blocks from chat responses into live SVG flowcharts. |
| `frontend/src/types.ts` | TypeScript interfaces for SSE trace events, approvals, capabilities, and batch data. |

### 5. Config, Dependencies & Tests
| File | Role |
| :--- | :--- |
| `requirements.txt` & `pyproject.toml` | Python dependencies (`fastapi`, `fastmcp`, `mcp`, `langgraph`, `langchain-mcp-adapters`, `deepagents`, `pytest`). |
| `.env.example` | Default environment variables (`LLM_BASE_URL`, `LLM_MODEL`, `DATABASE_URL`, `MCP_TRANSPORT`). |
| `tests/` | Pytest suite (`test_api.py`, `test_mcp_server.py`, `test_chat_host.py`, `test_agent_orchestrator.py`). |
