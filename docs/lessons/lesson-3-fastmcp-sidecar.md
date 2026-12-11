# Lesson 3: Designing AI-Shaped FastMCP Sidecars

> **Reading time:** ~5 min · **Level:** Intermediate · **Focus:** Analytical aggregation, LLM-friendly docstrings & multi-server boundaries

A natural question when starting with MCP is:
> *"If I already have a FastAPI REST API, why not just hand the OpenAPI spec to the LLM? Why build an MCP sidecar at all?"*

---

## 1. Thin REST Wrappers vs. "AI-Shaped" Tools

Compare two patterns in `mcp_server/server.py`:

- **Thin Wrapper (`list_batch_runs`)**: Wraps `GET /api/v1/batches` 1:1. Great for simple filtered lookups.
- **AI-Shaped Analytical Tool (`diagnose_stuck_or_failed_batches`)**:
  - With raw REST endpoints, a small local LLM (`qwen3:8b`) would have to call `/api/v1/summary`, parse 5 runs, call `/api/v1/batches/{id}` three separate times, and filter sub-steps itself.
  - Instead, **FastMCP executes those 4 HTTP calls in Python** in ~15ms and returns one clean JSON object—saving 3 LLM round-trips and preventing context bloat.
- **Deterministic Visualization Tool (`get_batch_workflow_diagram`)**:
  - Small 8B models frequently make syntax mistakes when hand-writing Mermaid diagrams.
  - FastMCP builds the exact `flowchart LR` deterministically from `BatchStep` rows, and the LLM simply embeds it verbatim.

---

## 2. Type Hints & Docstrings = The LLM's UI

In REST APIs, Swagger docs are written for **human developers**. In FastMCP, Python type hints and docstrings compile into **JSON Schema** that the **LLM** reads at runtime:

```python
@mcp.tool()
async def list_batch_trades(
    batch_run_id: str,
    status: Optional[str] = None,
    latest_only: bool = True,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List trade executions inside a batch_run_id, optionally filtered by status (SUCCESS, FAILED, STUCK)."""
```

Listing the exact enum values `(SUCCESS, FAILED, STUCK)` inside the docstring prevents an 8B model from guessing `status="ERROR"` and getting zero matches.

---

## 3. Multi-Server Composition (Domain Boundaries)

In real systems, different teams own different domains. Instead of building one giant monolith, MCP encourages **focused servers** composed by the Agent:

```mermaid
flowchart LR
    Agent["Agent Orchestrator<br/>(MultiServerMCPClient)"] --> Risk["risk-batch-mcp (9 Tools)"]
    Agent --> Infra["infra-ops-mcp (3 Tools: locks & tickets)"]
    Agent --> Mkt["market-data-mcp (2 Tools: feed health)"]
```

- `risk-batch-mcp` knows about batches, steps, and trades.
- `infra-ops-mcp` knows about distributed worker locks (`risk-grid-04`) and incident tickets.
- `market-data-mcp` knows whether upstream feeds (`EQ_VOL_SURFACE`, `COUNTERPARTY_LEI_MASTER`) are patched or missing.

---

!!! tip "Try It Live (Optional)"
    Run the standalone CLI inspector (requires FastAPI on `:8000`) to see `risk-batch-mcp` without any LLM involved:
    ```bash
    python -m mcp_server.verify_mcp
    ```

---

**Next:** [Lesson 4: Agent Orchestrators (LangGraph, DeepAgents & Harnesses)](lesson-4-agent-orchestrator.md)
