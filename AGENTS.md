# AGENTS.md

Instructions for AI coding agents working in `mcp-sidecar-playground`.

## Environment & Tooling

- **Python**: Use Python 3.11+ inside your activated virtual environment (`python`, `pip`, `pytest`).
- **Local LLM**: Ollama (`qwen3:8b`) via OpenAI-compatible API at `http://localhost:11434/v1`. Never add external/cloud LLM dependencies.
- **Database**: SQLite at `data/risk_batches.db` (created/reset via `backend/scripts/seed_db.py`).

## Directory Conventions

- `agent_orchestrator/`: Agent layer (`langgraph_agent.py`, `deep_agent_runner.py`, `knowledge.py`, `skills/*.md`) sitting between UI and MCP.
- `mcp_server/`: FastMCP sidecar (`server.py`, `verify_mcp.py`) exposing Tools, Resources, and Prompts.
- `backend/app/models.py`: SQLAlchemy ORM models (`BatchDefinition`, `BatchRun`, `BatchStep`, `TradeExecution`).
- `backend/app/schemas.py`: Pydantic v2 request/response schemas.
- `backend/app/routers/`: FastAPI route modules grouped by resource (`batches.py`, `trades.py`, `summary.py`, `chat.py`).
- `backend/app/host/mcp_host.py`: Baseline Raw MCP Host loop (kept for side-by-side comparison with LangGraph/DeepAgents).
- `backend/scripts/seed_db.py`: Deterministic seed generator. Always keep `seed_database()` idempotent (clears and re-creates rows cleanly) and testable with an in-memory or temp SQLite URL.
- `docs/`: Educational architecture, agent, and MCP concept docs—update **all** affected docs whenever changing architecture, tools, or workflows.
- `.antigravity/skills/`: Repo-local skills for extending experiments and seed scenarios.

## Testing

Run all tests after any backend or MCP change:

```bash
pytest -v
```
