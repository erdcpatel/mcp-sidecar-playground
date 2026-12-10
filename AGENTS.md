# AGENTS.md

Instructions for AI coding agents working in `mcp-sidecar-playground`.

## Environment & Tooling

- **Python**: Use Python 3.11+ inside your activated virtual environment (`python`, `pip`, `pytest`).
- **Local LLM**: Ollama (`qwen3:8b`) via OpenAI-compatible API at `http://localhost:11434/v1`. Never add external/cloud LLM dependencies.
- **Database**: SQLite at `data/risk_batches.db` (created/reset via `backend/scripts/seed_db.py`).

## Directory Conventions

- `backend/app/models.py`: SQLAlchemy ORM models (`BatchDefinition`, `BatchRun`, `BatchStep`, `TradeExecution`).
- `backend/app/schemas.py`: Pydantic v2 request/response schemas.
- `backend/app/routers/`: FastAPI route modules grouped by resource (`batches.py`, `trades.py`, `summary.py`).
- `backend/scripts/seed_db.py`: Deterministic seed generator. Always keep `seed_database()` idempotent (clears and re-creates rows cleanly) and testable with an in-memory or temp SQLite URL.
- `docs/`: Educational architecture and MCP concept docs—update them whenever adding new MCP primitives or experiments.
- `.antigravity/skills/`: Repo-local skills for extending experiments and seed scenarios.

## Testing

Run all tests after any backend or MCP change:

```bash
pytest -v
```
