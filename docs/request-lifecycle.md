# End-to-End Request Lifecycle: From Chat Query to MCP Tool Execution

This guide traces what happens behind the scenes when you ask a question in the React Chat UI—using the example:

> **"Compare `EOD_GREEKS_RISK` Day-over-Day and find which sub-step slowed down."**

A core principle of MCP is **separation of concerns**: the local LLM (`qwen3:8b`) **never** touches SQLite, SQL, or FastAPI URLs directly. It only sees MCP tool schemas and JSON results.

---

## 1. Who Is Responsible for What

| Component | Code Location | Responsibility |
| :--- | :--- | :--- |
| **React UI (Client)** | `frontend/src/App.tsx` | Sends chat messages, transport mode (`stdio` or `streamable-http`), and attached resource URIs to `/api/v1/chat/stream`; renders SSE `trace` cards and markdown `token` replies. |
| **FastAPI MCP Host (Orchestrator)** | `backend/app/routers/chat.py`, `backend/app/host/mcp_host.py` | Opens the MCP `ClientSession`, converts MCP tool schemas into OpenAI-compatible tool JSON, runs the multi-turn loop with Ollama, and executes tool calls on the LLM's behalf. |
| **Ollama (`qwen3:8b`) (Reasoning Engine)** | Local `:11434/v1` | Decides *which* tool(s) to invoke and with *what* arguments (Turn 1), then synthesizes the returned JSON into a human-readable answer (Turn 2). |
| **FastMCP Server (Capability Sidecar)** | `mcp_server/server.py` | Exposes AI-friendly Tools (`compare_batch_dod`), Resources (`risk://failure-codes`), and Prompts. Adds analytical logic (e.g., `top_bottleneck_step`) on top of REST APIs. |
| **FastAPI Domain API + SQLite (Source of Truth)** | `backend/app/routers/batches.py`, `data/risk_batches.db` | Queries `BatchRun` and `BatchStep` tables and computes raw Day-over-Day deltas. |

---

## 2. Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as React UI (App.tsx)
    participant Host as FastAPI MCP Host (mcp_host.py)
    participant MCP as FastMCP Server (server.py)
    participant LLM as Ollama qwen3:8b (:11434)
    participant API as FastAPI Domain API + SQLite

    User->>UI: Ask "Compare EOD_GREEKS_RISK Day-over-Day..."
    UI->>Host: POST /api/v1/chat/stream (SSE)
    Host->>MCP: initialize (stdio or streamable-http)
    Note over UI,Host: Trace: mcp_connect
    Host->>MCP: list_tools()
    MCP-->>Host: 8 MCP tool schemas
    Note over UI,Host: Trace: tools_list
    Host->>MCP: read_resource("risk://failure-codes")
    MCP-->>Host: Runbook markdown
    Note over UI,Host: Trace: resource_read
    Host->>LLM: Turn 1: messages + 8 tool schemas
    Note over UI,Host: Trace: llm_request
    LLM-->>Host: tool_call: compare_batch_dod(batch_name="EOD_GREEKS_RISK")
    Note over UI,Host: Trace: mcp_tool_call
    Host->>MCP: call_tool("compare_batch_dod", {"batch_name": "EOD_GREEKS_RISK"})
    MCP->>API: GET /api/v1/batches/compare-dod?batch_name=EOD_GREEKS_RISK
    API-->>MCP: Current vs previous run + step_deltas
    MCP-->>Host: JSON + top_bottleneck_step (PRICING_VALUATION)
    Note over UI,Host: Trace: mcp_tool_result
    Host->>LLM: Turn 2: messages + tool result
    Note over UI,Host: Trace: llm_request
    LLM-->>Host: Final markdown summary (tool_calls: [])
    Note over UI,Host: Trace: llm_response
    Host-->>UI: SSE event: token + done
    UI-->>User: Rendered markdown tables + Live Trace timeline
```

---

## 3. Step-by-Step Breakdown (Mapped to Live Trace Events)

1. **UI → Host (`POST /api/v1/chat/stream`)**
   - `sendMessage()` in `frontend/src/App.tsx` opens an SSE stream to `chat_stream()` in `backend/app/routers/chat.py`.
2. **Host → FastMCP: Connect & Negotiate (`mcp_connect`)**
   - `open_mcp_session()` spawns `python -m mcp_server.server --transport stdio` (or connects to `http://127.0.0.1:8001/mcp` for `streamable-http`) and performs the MCP `initialize` handshake.
3. **Host → FastMCP: Tool Discovery (`tools_list`)**
   - The Host calls `session.list_tools()`, receives all 8 MCP tools, and converts them via `mcp_tools_to_openai()` into OpenAI-compatible function schemas.
4. **Host → FastMCP: Resource Injection (`resource_read`)**
   - For each attached resource chip in the UI header (e.g., `risk://failure-codes`), the Host calls `session.read_resource(uri)` and appends the content to the system prompt.
5. **Host → Ollama: Turn 1 Decision (`llm_request` → `mcp_tool_call`)**
   - `qwen3:8b` inspects the prompt and tool schemas, recognizes `EOD_GREEKS_RISK` + Day-over-Day comparison, and emits `compare_batch_dod(batch_name="EOD_GREEKS_RISK")`.
6. **Host → FastMCP → Domain API → SQLite (`mcp_tool_result`)**
   - The Host executes `session.call_tool(...)`. FastMCP calls `GET /api/v1/batches/compare-dod`, which queries `data/risk_batches.db`, computes per-step deltas, and enriches the result with `top_bottleneck_step` (`PRICING_VALUATION`).
7. **Host → Ollama: Turn 2 Synthesis (`llm_request` → `llm_response`)**
   - The Host appends the tool result (`role: "tool"`) and calls `qwen3:8b` again. With exact numbers in context, the model produces the final markdown response.
8. **Host → UI (`token` + `done`)**
   - FastAPI streams the final `token` and `done` SSE events. React renders the markdown tables in the chat pane and preserves the full protocol timeline in **Live Trace**.

---

## 4. Why This Architecture Matters

- **Model Portability**: Swap `qwen3:8b` for any other tool-calling local model (`llama3.1:8b`, `qwen2.5:14b`) with zero changes to `mcp_server/` or `backend/app/routers/`.
- **Client Portability**: Any MCP-compatible client (Claude Desktop, Cursor, Antigravity, or a custom CLI) can connect to `mcp_server/server.py` and reuse the exact same Tools, Resources, and Prompts.
