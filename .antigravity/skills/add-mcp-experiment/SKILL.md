---
name: add-mcp-experiment
description: Add a new MCP tool, resource, prompt, or protocol experiment to the MCP Sidecar Playground.
---

# Add an MCP Experiment

Follow these steps when adding a new learning experiment to `mcp-sidecar-playground`:

1. **Decide the Primitive**:
   - **Tool** (`@mcp.tool()`): Use when the local LLM (`qwen3:8b`) should autonomously decide to call it. Keep docstrings concise and parameter types explicit so small local models call them reliably.
   - **Resource** (`@mcp.resource("risk://...")`): Use for read-only reference context (schemas, failure codebooks, static reports).
   - **Prompt** (`@mcp.prompt()`): Use for user-triggered investigation templates.
2. **Backend First (if data is needed)**:
   - If the capability needs new domain data or queries, add the FastAPI endpoint under `backend/app/routers/` and a corresponding pytest in `tests/`.
   - Keep `mcp_server/` thin for CRUD (calling FastAPI via `httpx.AsyncClient`), and put MCP-specific aggregation, progress reporting, or formatting inside `mcp_server/`.
3. **Document the Learning Point**:
   - Add a short section to `docs/mcp-concepts.md` explaining what the experiment demonstrates and what to look for in the MCP Trace Inspector.
4. **Verify**:
   - Run `/Users/dhavalpatel/workspace/venv/py313/bin/pytest -v` before finishing.
