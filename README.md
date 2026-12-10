# MCP Sidecar Playground

A 100% local, hands-on learning playground for the **Model Context Protocol (MCP)** using **FastMCP**, **FastAPI**, **Ollama (`qwen3:8b`)**, and a **React** chat + protocol-inspector UI.

The playground is modeled around a **Daily Batch Finance Risk Calculations** domain so you can experiment with realistic multi-step investigations, Day-over-Day (DoD) comparisons, stuck-batch diagnostics, and versioned trade re-runs.

## Architecture Overview

```
React Chat & MCP Lab UI  <──(SSE + HTTP)──>  FastAPI (Host / Agent Loop + Domain REST API)
                                                  │                    │
                                        (MCP stdio / HTTP)    (OpenAI-compatible /v1)
                                                  ▼                    ▼
                                            FastMCP Server       Ollama (qwen3:8b)
                                                  │
                                          (REST + native logic)
                                                  ▼
                                        SQLite (data/risk_batches.db)
```

## Project Layout

- `backend/` — FastAPI domain REST API, SQLAlchemy async models, deterministic seed data, and (Phase 3) MCP Host + Local LLM orchestrator.
- `mcp_server/` — (Phase 2) FastMCP server exposing API-backed tools, native analytical tools, MCP resources, and MCP prompts.
- `frontend/` — (Phase 4) React + Vite + TypeScript chat window and live MCP protocol trace inspector.
- `docs/` — Deep-dive guides on [architecture](docs/architecture.md), [MCP concepts](docs/mcp-concepts.md), [end-to-end request lifecycle](docs/request-lifecycle.md), [supported queries](docs/supported-queries.md), and the [demo & validation guide](docs/demo-guide.md).
- `.antigravity/skills/` — Repo-local agent skills for adding MCP experiments and seeding new risk scenarios.
- `tests/` — Pytest suite for API, seed data, and MCP behavior.

## Quickstart (Phase 1: Domain API & Seed Data)

Using `/Users/dhavalpatel/workspace/venv/py313/bin/python`:

```bash
# 1. Seed the SQLite database (14 business days of daily risk batches)
/Users/dhavalpatel/workspace/venv/py313/bin/python -m backend.scripts.seed_db

# 2. Run the FastAPI server
/Users/dhavalpatel/workspace/venv/py313/bin/uvicorn backend.app.main:app --reload --port 8000

# 3. Explore interactive OpenAPI docs
open http://localhost:8000/docs

# 4. Run tests
/Users/dhavalpatel/workspace/venv/py313/bin/pytest
```

## Phase 2: FastMCP Server

With FastAPI running on `:8000`, you can inspect and test the FastMCP server directly:

```bash
# Verify stdio transport end-to-end (lists tools, resources, prompts, calls tools)
/Users/dhavalpatel/workspace/venv/py313/bin/python -m mcp_server.verify_mcp

# Or run FastMCP over Streamable HTTP on :8001/mcp
/Users/dhavalpatel/workspace/venv/py313/bin/python -m mcp_server.server --transport streamable-http
```

## Phase 3 & 4: Local LLM (`qwen3:8b`) + React Chat & MCP Inspector UI

1. **Start Ollama** (and ensure `qwen3:8b` is pulled):
   ```bash
   ollama serve
   ollama pull qwen3:8b
   ```

2. **Build the React UI** (so FastAPI serves it directly at `http://localhost:8000`) **or** run Vite in dev mode:
   ```bash
   cd frontend && npm run build
   # Then start FastAPI:
   /Users/dhavalpatel/workspace/venv/py313/bin/uvicorn backend.app.main:app --reload --port 8000
   ```
   Open **http://localhost:8000** for the built-in AI Chat + Live MCP Protocol Inspector (or `cd frontend && npm run dev` for hot-reload on `:5173`).

3. *(Optional)* To test **`streamable-http`** transport in the UI, start the FastMCP HTTP server in another terminal:
   ```bash
   /Users/dhavalpatel/workspace/venv/py313/bin/python -m mcp_server.server --transport streamable-http
   ```

## Roadmap

- [x] **Phase 0**: Repo structure, documentation, and agent skills
- [x] **Phase 1**: SQLite risk-batch schema, deterministic seed generator, and FastAPI REST API
- [x] **Phase 2**: FastMCP server (Tools, Resources, Prompts, `stdio` + `streamable-http`)
- [x] **Phase 3**: Local LLM (`ollama` / `qwen3:8b`) + MCP Host orchestrator with SSE trace streaming
- [x] **Phase 4**: React Chat Window + Live MCP Protocol Inspector UI
- [ ] **Phase 5**: Advanced MCP experiments (progress notifications, elicitation, tool-description sensitivity)
