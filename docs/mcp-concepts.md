# MCP Concepts & Learning Guide

The **Model Context Protocol (MCP)** standardizes how an AI Host application connects a Language Model to external context and actions.

## 1. The Three Roles in MCP

```mermaid
flowchart LR
    Host["MCP Host (FastAPI + React UI)"] -->|"1:1"| Client["MCP ClientSession"]
    Client <-->|"stdio or streamable-http"| Server["FastMCP Server (risk-batch-mcp)"]
    subgraph Server
        T["Tools (Model-controlled)"]
        R["Resources (App-controlled)"]
        P["Prompts (User-controlled)"]
    end
```

1. **Host**: The application the user interacts with (our FastAPI chat orchestrator + React UI). It manages the LLM and one or more MCP Clients.
2. **Client**: Protocol connector inside the Host (`mcp.ClientSession`) that maintains a 1:1 connection to an MCP Server.
3. **Server**: Our `FastMCP` process exposing capabilities over a transport.

## 2. Core MCP Primitives

| Primitive | Who Controls It? | What It's For | Example in This Playground |
| :--- | :--- | :--- | :--- |
| **Tools** | **Model-controlled** (LLM decides when to call) | Actions, queries, computations, mutations | `list_batch_runs`, `compare_batch_dod`, `rerun_failed_trades` |
| **Resources** | **Application-controlled** (Host/User attaches) | Read-only reference data, schemas, runbooks | `risk://failure-codes`, `risk://glossary`, `risk://batches/{id}/report` |
| **Prompts** | **User-controlled** (Slash commands / templates) | Reusable investigation workflows | `investigate_batch_failure`, `dod_comparison_brief` |

## 3. Transports You Will Experiment With

- **`stdio`**: Host spawns the FastMCP server as a child process and communicates over `stdin`/`stdout` JSON-RPC. Zero network overhead; ideal for local sidecars.
- **`streamable-http`**: FastMCP runs as an independent HTTP server (`/mcp`), supporting streaming responses and server-to-client notifications. Ideal for shared or containerized sidecars.

## 4. What to Watch in the Live Trace Panel

When you ask a question in the UI, observe the exact sequence:
1. `initialize` -> Capability negotiation between Host and FastMCP.
2. `tools/list` -> Host fetches tool schemas and converts them to OpenAI `tools` JSON for `qwen3:8b`.
3. `LLM Turn 1` -> `qwen3:8b` decides whether to answer directly or emit `tool_calls`.
4. `tools/call` -> Host forwards the call to FastMCP, which calls FastAPI (or runs native logic) and returns `CallToolResult`.
5. `LLM Turn 2..N` -> `qwen3:8b` synthesizes the final answer (or chains another tool call).
