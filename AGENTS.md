# AGENTS.md

Instructions for AI coding agents working in `mcp-sidecar-playground`.

## Environment & Tooling

- **Python**: Use Python 3.11+ inside your activated virtual environment (`python`, `pip`, `pytest`).
- **Local LLM**: Ollama (`qwen3:8b`) via OpenAI-compatible API at `http://localhost:11434/v1`. Never add external/cloud LLM dependencies.
- **Database**: SQLite at `data/risk_batches.db` (created/reset via `backend/scripts/seed_db.py`).

## Directory Conventions

- `agent_orchestrator/`: Agent layer (`langgraph_agent.py`, `deep_agent_runner.py`, `knowledge.py`, `skills/*.md`) sitting between UI and MCP.
- `mcp_server/`: Multi-server FastMCP sidecars (`server.py`, `infra_ops_server.py`, `market_data_server.py`, `verify_mcp.py`) exposing 14 Tools, 3 Resources, and 2 Prompts.
- `backend/app/models.py`: SQLAlchemy ORM models (`BatchDefinition`, `BatchRun`, `BatchStep`, `TradeExecution`).
- `backend/app/schemas.py`: Pydantic v2 request/response schemas.
- `backend/app/routers/`: FastAPI route modules grouped by resource (`batches.py`, `trades.py`, `summary.py`, `chat.py`).
- `backend/app/host/mcp_host.py`: Baseline Raw MCP Host loop (kept for side-by-side comparison with LangGraph/DeepAgents).
- `backend/scripts/seed_db.py`: Deterministic seed generator. Always keep `seed_database()` idempotent (clears and re-creates rows cleanly) and testable with an in-memory or temp SQLite URL.
- `docs/`: Educational architecture, agent, and MCP concept docs.
- `.antigravity/skills/`: Repo-local skills for extending experiments and seed scenarios.

## Documentation Sync Rule (Mandatory)

- **Every single change** to architecture, tools, MCP servers, agent workflows, skills, API routes, or UI behavior **must** update all affected docs in the same change (`README.md`, `docs/architecture.md`, `docs/agent-architecture.md`, `docs/request-lifecycle.md`, `docs/mcp-concepts.md`, `docs/repo-map.md`, `docs/supported-queries.md`, `docs/demo-guide.md`, and any relevant `docs/usecase-*.md`). Never leave stale tool counts, single-server diagrams, or outdated flows behind.

## Testing

Run all tests after any backend or MCP change:

```bash
pytest -v
```
