# End-to-End Request Lifecycle: From Chat Query to Agent & MCP Execution

This guide traces what happens behind the scenes when you ask a question in the React Chat UI (using the default **LangGraph** mode)—for example:

> **"Compare `EOD_GREEKS_RISK` Day-over-Day and find which sub-step slowed down."**

The local LLM (`qwen3:8b`) **never** touches SQLite, SQL, or FastAPI URLs directly. It only sees the Skill/Knowledge injected by the Agent Orchestrator and the **14 MCP tools** exposed across **3 FastMCP servers** (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`).

---

## 1. Who Is Responsible for What

| Component | Code Location | Responsibility |
| :--- | :--- | :--- |
| **React UI (Client)** | `frontend/src/App.tsx` | Sends chat messages, `thread_id` (multi-turn memory), attached MCP resource URIs, agent mode (`langgraph`, `deepagent`, `raw`), and transport (`stdio`, `streamable-http`) to `/api/v1/chat/stream`; renders markdown, Mermaid SVGs, HITL approval cards, and **Live Trace**. |
| **FastAPI Chat Gateway** | `backend/app/routers/chat.py` | Routes `/api/v1/chat/stream` (including `attach_resources` and `thread_id`) to the selected orchestrator and `/api/v1/chat/approve` to resume paused LangGraph interrupts. |
| **Agent Orchestrator** | `agent_orchestrator/langgraph_agent.py`, `skills/*.md`, `knowledge.py` | Runs the `StateGraph`: reads attached MCP resources (`resource_read`), loads the matching SOP Skill, retrieves local Knowledge, binds MCP tools via `langchain-mcp-adapters`, preserves multi-turn state via `MemorySaver`, and enforces the `approval_gate` (`interrupt()`) before mutating tools. |
| **Ollama (`qwen3:8b`)** | Local `:11434/v1` | Decides *which* MCP tool(s) to call and with *what* arguments (Turn 1), then synthesizes the returned JSON into a structured answer (Turn 2). |
| **FastMCP Sidecars** | `mcp_server/server.py`, `infra_ops_server.py`, `market_data_server.py` | **3 MCP servers** exposing **14 Tools**, 3 Resources, and 2 Prompts over `stdio` or `streamable-http`. |
| **FastAPI Domain API + SQLite** | `backend/app/routers/batches.py`, `data/risk_batches.db` | Queries `BatchRun` and `BatchStep` tables and computes raw Day-over-Day deltas. |

---

## 2. Sequence Diagram (Default `LangGraph` Mode)

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as React UI (App.tsx)
    participant Agent as Agent Orchestrator (langgraph_agent.py)
    participant MCP as FastMCP Server (server.py)
    participant LLM as Ollama qwen3:8b (:11434)
    participant API as FastAPI Domain API + SQLite

    User->>UI: Ask "Compare EOD_GREEKS_RISK Day-over-Day..."
    UI->>Agent: POST /api/v1/chat/stream (mode="langgraph")
    Agent->>MCP: MultiServerMCPClient.get_tools() across 3 servers
    MCP-->>Agent: 14 MCP tools (risk-batch, infra-ops, market-data)
    Note over UI,Agent: Trace: mcp_connect + tools_list
    Agent->>Agent: prepare_context (load dod-regression-review.md + knowledge.py)
    Note over UI,Agent: Trace: graph_node + skill_loaded + knowledge_hit
    Agent->>LLM: agent_node Turn 1 (Skill + Knowledge + 14 tools)
    LLM-->>Agent: tool_call: compare_batch_dod(batch_name="EOD_GREEKS_RISK")
    Note over UI,Agent: Trace: mcp_tool_call
    Agent->>MCP: tool_node -> call_tool("compare_batch_dod")
    MCP->>API: GET /api/v1/batches/compare-dod?batch_name=EOD_GREEKS_RISK
    API-->>MCP: Current vs previous run + step_deltas
    MCP-->>Agent: JSON + top_bottleneck_step (PRICING_VALUATION)
    Note over UI,Agent: Trace: mcp_tool_result
    Agent->>LLM: agent_node Turn 2 (messages + tool result)
    LLM-->>Agent: Final markdown summary + SLA alert
    Note over UI,Agent: Trace: llm_response
    Agent-->>UI: SSE event: token + done
    UI-->>User: Rendered markdown table + Live Trace timeline
```

*(If the LLM calls a mutating tool like `rerun_failed_trades`, `route_after_agent` sends it to `approval_gate`, which emits `approval_required` and pauses until the user clicks **Approve & Execute** or **Reject**.)*

---

## 3. Step-by-Step Breakdown (Mapped to Live Trace Events)

1. **UI → Gateway (`POST /api/v1/chat/stream`)**: `sendMessage()` opens an SSE stream with `mode: "langgraph"` (or `"deepagent"` / `"raw"`).
2. **Agent → FastMCP (`mcp_connect` → `tools_list`)**: `MultiServerMCPClient` connects to all 3 MCP servers (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`) and discovers all 14 MCP tools.
3. **Agent Context Preparation (`graph_node: prepare_context` → `skill_loaded` → `knowledge_hit`)**: `select_skill_name()` loads `dod-regression-review.md` and `retrieve_knowledge()` pulls the `EOD_GREEKS_RISK` SLA policy.
4. **Agent → Ollama (`graph_node: agent_node` → `mcp_tool_call`)**: `qwen3:8b` emits `compare_batch_dod(batch_name="EOD_GREEKS_RISK")`.
5. **Agent → FastMCP → Domain API → SQLite (`graph_node: tool_node` → `mcp_tool_result`)**: FastMCP calls `GET /api/v1/batches/compare-dod`, computes `top_bottleneck_step`, and returns the JSON.
6. **Agent → Ollama (`graph_node: agent_node` → `llm_response`)**: `qwen3:8b` synthesizes the final markdown table and SLA comparison.
7. **Agent → UI (`token` + `done`)**: React renders the formatted tables/diagrams on the left and keeps the full timeline in **Live Trace**.
