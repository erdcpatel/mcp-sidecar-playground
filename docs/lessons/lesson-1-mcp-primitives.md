# Lesson 1: What Is MCP? (Tools, Resources & Prompts)

> **Reading time:** ~5 min · **Level:** Beginner · **Focus:** Model-controlled Tools, App-controlled Resources & User-controlled Prompts

## 1. What Is MCP (Model Context Protocol)?

**MCP** is an open standard that defines **how an AI application connects to external data and capabilities**.

Think of MCP like **USB-C for AI**:

- Before USB-C, every device needed a different proprietary cable.
- Before MCP, every AI app had to write custom integration code for every database, REST API, Jira, or Slack instance.
- With MCP, you wrap your system **once** in an **MCP Server**, and *any* **MCP Client/Host** (LangGraph, Claude Desktop, Cursor, Antigravity) can discover and use it immediately.

### The 3 Roles in MCP

1. **MCP Host**: The user-facing app (our FastAPI + LangGraph/React app).
2. **MCP Client**: The protocol connector inside the Host (`MultiServerMCPClient` or `mcp.ClientSession`).
3. **MCP Server**: A lightweight sidecar (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`) exposing **Tools**, **Resources**, and **Prompts**.

---

## 2. The Three Core Primitives

The most important design rule in MCP is **who controls each primitive**:

| Primitive | Who Controls It? | Analogy | Purpose |
| :--- | :--- | :--- | :--- |
| **Tools** | **Model-controlled** (LLM decides when to call) | **Hands** (Actions & Queries) | Fetch live data, run analytics, or mutate state |
| **Resources** | **Application-controlled** (Host/User attaches) | **Reference Binder** (Read-only Context) | Provide schemas, glossaries, or runbooks |
| **Prompts** | **User-controlled** (User/UI selects) | **Saved Playbooks** | Standardize multi-step investigations |

---

### A. Tools (`@mcp.tool()`) — *Model-Controlled*

- **What it means**: Typed Python functions whose name, docstring, and parameters become **JSON Schema** for the LLM. The LLM decides *if* and *when* to call them.
- **Concrete Examples**:
  - `get_daily_summary(business_date)` — aggregate counts across all batches
  - `compare_batch_dod(batch_name)` — Day-over-Day sub-step duration diff
  - `rerun_failed_trades(batch_run_id)` — mutates SQLite to create `v2` trade executions
- **Why it's important**: Grounds the LLM in **live, exact numbers** instead of hallucination, and lets the Agent gate dangerous mutations before execution.

---

### B. Resources (`@mcp.resource("risk://...")`) — *Application-Controlled*

- **What it means**: Read-only data identified by a logical URI (like `risk://failure-codes` or a dynamic template `risk://batches/{batch_run_id}/report`).
- **Where can Resources come from?**
  1. **Inside the repo (Static)**: Glossaries or error codebooks versioned in Git.
  2. **Live DB / Internal API (Dynamic)**: Formatted reports generated on demand.
  3. **External URLs / SaaS / Storage**: Ops runbooks in Confluence/Notion or worker logs in S3—fetched by the MCP Server so credentials never touch the LLM.
- **Why it's important**: Saves LLM turns! Instead of wasting a turn calling a tool just to learn what `GRID_WORKER_LOCK_TIMEOUT` means, the Host attaches `risk://failure-codes` upfront.

---

### C. Prompts (`@mcp.prompt()`) — *User-Controlled*

- **What it means**: Reusable, parameterized prompt templates stored *on the MCP Server* (e.g., `investigate_batch_failure(batch_run_id)`).
- **Why it's important**: Domain teams can ship **best-practice investigation workflows** inside the MCP server itself, giving every user consistent results.

---

!!! tip "Try It Live (Optional)"
    1. Open `http://localhost:8000` and click the **MCP Capabilities** tab on the right to browse all **14 Tools**, **3 Resources**, and **2 Prompts**.
    2. Toggle **`failure-codes`** off vs. on in the top **Attach** bar and ask: *"What does `GRID_WORKER_LOCK_TIMEOUT` mean and how do we fix it?"*—watch `resource_read` appear in **Live Trace**.

---

**Next:** [Lesson 2: Transports (`stdio` vs `streamable-http`) & JSON-RPC Under the Hood](lesson-2-transports.md)
