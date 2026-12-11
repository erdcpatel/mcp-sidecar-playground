# Lesson 0: The Big Picture & Mental Model

> **Reading time:** ~4 min · **Level:** Beginner · **Focus:** Why MCP exists & the 4-layer architecture

!!! note "No Setup Required"
    You can read and understand this entire learning path without cloning or running the repository. If you *do* have the app running locally, each lesson ends with an optional **Try It Live** lab.

---

## 1. What Problem Are We Solving?

Imagine you run a financial risk platform with:

- A **SQLite database** storing daily risk batch runs (`EOD_VAR_CALC`, `EOD_GREEKS_RISK`, `INTRADAY_CREDIT_EXP`, `STRESS_TEST_CCAR`)
- A **REST API** (FastAPI) serving batch statuses, 6 sub-steps, and trade-level execution versions (`v1 → v2 → v3`)
- A **Local LLM** (`qwen3:8b` running in Ollama)

On its own, an LLM **cannot** open SQLite, send HTTP requests, or check a distributed worker lock. It only takes text in and outputs text (or structured tool-call JSON).

Without a standard architecture, every team hardcodes fragile one-off glue between their LLM and their databases. **MCP + an Agent Orchestrator** solves this with **4 clean layers**.

---

## 2. The 4-Layer Architecture

```mermaid
flowchart LR
    UI["1. React UI<br/>(The Cockpit)"] <-->|"SSE Events"| AGENT["2. Agent Orchestrator<br/>(The Coordinator)"]
    AGENT <-->|"Chat API"| LLM["Ollama qwen3:8b<br/>(The Reasoning Engine)"]
    AGENT <-->|"MCP JSON-RPC"| MCP["3. FastMCP Sidecars<br/>(The Standardized Adapters)"]
    MCP -->|"HTTP REST"| API["4. FastAPI Domain API<br/>(The Business Ledger)"]
    API <--> DB[("SQLite DB")]
```

| Layer | Analogy | What It Owns | What It NEVER Touches |
| :--- | :--- | :--- | :--- |
| **1. React UI** | **The Cockpit** | Chat bubbles, Mermaid workflow SVGs, Approval buttons, Live Trace | SQL, LLM prompts, MCP protocol |
| **2. Agent Orchestrator** | **The Coordinator** | Intent routing, SOP Skills, Knowledge retrieval, Approval gates | SQLite tables, REST business math |
| **3. FastMCP Sidecars** | **USB-C Adapters** | 14 Tools, 3 Resources, 2 Prompts over `stdio` / `streamable-http` | Which LLM you use, UI rendering |
| **4. FastAPI Domain API** | **The Vault & Ledger** | Database models, DoD calculations, trade re-run persistence | LLMs, Agents, MCP |

---

## 3. One Golden Rule

> **The LLM (`qwen3:8b`) NEVER talks to SQLite or FastAPI directly.**

When an analyst asks *"Why did `EOD_GREEKS_RISK` slow down today?"*:

1. The **Agent** asks the **MCP Server**: *"What tools do you have?"*
2. The **Agent** hands the question + tool schemas to **`qwen3:8b`**.
3. **`qwen3:8b`** replies: *"Call `compare_batch_dod(batch_name='EOD_GREEKS_RISK')`."*
4. The **Agent** sends that call to **FastMCP**, which queries **FastAPI → SQLite** and returns the exact JSON.
5. **`qwen3:8b`** reads the real numbers and writes the summary table.

!!! tip "Try It Live (Optional)"
    If you have the app running at `http://localhost:8000`, click the starter prompt **"Compare EOD_GREEKS_RISK Day-over-Day and find which sub-step slowed down."** and watch the **Live Trace** tab on the right—you will see all 5 steps happen in real time!

---

**Next:** [Lesson 1: What Is MCP? (Tools, Resources & Prompts)](lesson-1-mcp-primitives.md)
