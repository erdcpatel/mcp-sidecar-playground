# MCP Concepts & Learning Guide

The **Model Context Protocol (MCP)** standardizes how an AI Host application connects a Language Model to external context and actions.

## 1. The Three Roles in MCP

```mermaid
flowchart LR
    Agent["Agent Orchestrator (LangGraph / DeepAgents / Raw Host)"] -->|"MultiServerMCPClient / ClientSession"| Client["MCP Clients"]
    Client <-->|"stdio or streamable-http"| Server["3 FastMCP Servers<br/>(risk-batch, infra-ops, market-data)"]
    subgraph Server
        T["14 Tools (Model-controlled)"]
        R["3 Resources (App-controlled)"]
        P["2 Prompts (User-controlled)"]
    end
```

1. **Host / Agent Orchestrator**: The application layer (`agent_orchestrator/` + `backend/app/host/`) that manages the LLM (`qwen3:8b`), Skills, Knowledge, and MCP Client connections.
2. **Client**: Protocol connector (`langchain-mcp-adapters` `MultiServerMCPClient` or `mcp.ClientSession`) maintaining 1:1 connections to each MCP Server.
3. **Servers**: Three `FastMCP` processes (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`) exposing domain capabilities over `stdio` or `streamable-http`.

## 2. Core MCP Primitives

| Primitive | Who Controls It? | What It's For | Example in This Playground |
| :--- | :--- | :--- | :--- |
| **Tools** | **Model-controlled** (LLM decides when to call) | Actions, queries, computations, mutations | `list_batch_runs`, `compare_batch_dod`, `get_batch_workflow_diagram`, `rerun_failed_trades` |
| **Resources** | **Application-controlled** (Host/User attaches) | Read-only reference data, schemas, runbooks | `risk://failure-codes`, `risk://glossary`, `risk://batches/{id}/report` |
| **Prompts** | **User-controlled** (Slash commands / templates) | Reusable investigation workflows | `investigate_batch_failure`, `dod_regression_review` |

## 3. Transports You Will Experiment With

- **`stdio`**: Host spawns the FastMCP server as a child process and communicates over `stdin`/`stdout` JSON-RPC. Zero network overhead; ideal for local sidecars.
- **`streamable-http`**: FastMCP runs as an independent HTTP server (`/mcp`), supporting streaming responses and server-to-client notifications. Ideal for shared or containerized sidecars.

## 4. What to Watch in the Live Trace Panel

When you ask a question in **LangGraph** mode, observe the exact sequence:
1. `mcp_connect` + `tools_list` -> Agent discovers all 14 MCP tools across 3 servers.
2. `graph_node` (`prepare_context`) -> `skill_loaded` + `knowledge_hit` inject domain SOPs and SLA runbooks.
3. `graph_node` (`agent_node`) -> `qwen3:8b` decides whether to answer or emit `mcp_tool_call`.
4. `graph_node` (`tool_node` or `approval_gate`) -> Executes the MCP tool (or pauses for human approval on `rerun_failed_trades`) and emits `mcp_tool_result`.
5. `llm_response` -> `qwen3:8b` synthesizes the final answer.
