# Lesson 2: Transports (`stdio` vs `streamable-http`) & JSON-RPC Under the Hood

> **Reading time:** ~5 min · **Level:** Beginner · **Focus:** JSON-RPC 2.0, local `stdio` subprocesses & remote `streamable-http`

In Lesson 1, we learned **what** an MCP Server exposes (Tools, Resources, Prompts).
Now let's see **how** the Host/Agent talks to the MCP Server over the wire.

---

## 1. The Wire Format: JSON-RPC 2.0

Regardless of transport, every MCP message is a **JSON-RPC 2.0** object:

- **Request**: `{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "compare_batch_dod", "arguments": {"batch_name": "EOD_GREEKS_RISK"}}}`
- **Response**: `{"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": "..."}]}}`
- **Notification** (one-way, no `id`): `{"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progress": 1, "total": 3}}`

---

## 2. The Two Standard MCP Transports

```mermaid
flowchart LR
    subgraph STDIO["stdio Transport (Local Subprocess)"]
        H1["Host / Agent"] -->|"stdin (JSON-RPC)"| P1["python -m mcp_server.server"]
        P1 -->|"stdout (JSON-RPC)"| H1
    end
    subgraph HTTP["streamable-http Transport (Network Server)"]
        H2["Host / Agent"] -->|"HTTP POST /mcp"| P2["FastMCP HTTP Server (:8001)"]
        P2 -->|"JSON or SSE Stream"| H2
    end
```

### A. `stdio` (Standard Input / Output)

- **How it works**: The Host spawns the MCP server as a **child subprocess**, writes JSON-RPC to `stdin`, and reads responses from `stdout`.
- **Critical rule**: Never `print()` debug logs to `stdout` in a `stdio` server (use `stderr` or `show_banner=False`), or you will corrupt the JSON-RPC stream.
- **Best for**: Local desktop tools, CLI sidecars, zero-port setup.
- **Trade-off**: ~400–600ms process spawn overhead per connection.

### B. `streamable-http` (HTTP + SSE)

- **How it works**: The MCP server runs independently on a port (e.g., `http://127.0.0.1:8001/mcp`). The Host sends JSON-RPC via HTTP `POST` and receives JSON or SSE streams.
- **Best for**: Microservices, Docker containers, shared team servers, or remote hosts.
- **Trade-off**: You must start and manage the server process and port separately.

---

## 3. The 4-Step Connection Lifecycle

Every MCP session follows this exact handshake:

1. **`initialize`**: Host and Server negotiate protocol version and capabilities.
2. **`notifications/initialized`**: Handshake complete (`mcp_connect` in Live Trace).
3. **Discovery (`tools/list`, `resources/list`, `prompts/list`)**: Host fetches schemas for the LLM (`tools_list` in Live Trace).
4. **Execution (`tools/call`, `resources/read`, `prompts/get`)**: Host invokes capabilities on demand.

---

!!! tip "Try It Live (Optional)"
    1. Run a query in **stdio** mode and check the `mcp_connect` latency in **Live Trace** (~500ms).
    2. In a second terminal, start `python -m mcp_server.server --transport streamable-http`, switch **Transport → `streamable-http`** in the UI header, and re-run—notice `mcp_connect` drops to a few milliseconds!

---

**Next:** [Lesson 3: Designing AI-Shaped FastMCP Sidecars](lesson-3-fastmcp-sidecar.md)
