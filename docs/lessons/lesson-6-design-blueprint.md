# Lesson 6 (Capstone): Pre-Build Discovery & Design Blueprint

> **Reading time:** ~6 min · **Level:** All Levels · **Focus:** Requirement gathering, capability mapping, safety gates & design worksheet

Now that you understand **MCP Primitives** (Lesson 1), **Transports** (Lesson 2), **AI-Shaped Sidecars** (Lesson 3), **Agent Orchestrators & HITL** (Lesson 4), and **Streaming UIs** (Lesson 5), here is the exact **pre-build checklist** to follow before writing line 1 of code for any new complex system.

---

## 1. Gather Real User Questions First (Not API Endpoints)

- **Common mistake**: Starting from *"I have 40 REST endpoints, let's expose all 40 as MCP tools."* Too many raw tools confuse LLMs—especially local 8B models.
- **What to do instead**: Interview domain users and collect their **top 10–15 real questions** (e.g., *"Why was today's batch slower than yesterday?"*, *"Which trades failed and can we safely re-run them?"*). Every tool you build should trace back to a real user question.

---

## 2. Map System Boundaries → Decide How Many MCP Servers

Don't build one giant monolith. Group tools by **team and data ownership**:
- `risk-batch-mcp` — batch runs, sub-steps, trade executions
- `infra-ops-mcp` — distributed grid locks & incident tickets
- `market-data-mcp` — upstream feed health

Keeping each server focused (**~5–12 tools**) makes tool selection accurate and lets teams deploy independently.

---

## 3. Primitive Decision Tree (Tool vs. Resource vs. Prompt vs. Skill)

```mermaid
flowchart TD
    Q["New Capability"] --> A{"Does it query live data,<br/>compute, or change state?"}
    A -->|"Yes"| TOOL["MCP Tool (@mcp.tool)"]
    A -->|"No"| B{"Is it read-only reference<br/>context (glossary, runbook)?"}
    B -->|"Yes"| RES["MCP Resource (@mcp.resource)"]
    B -->|"No"| C{"Is it a user-triggered<br/>investigation template?"}
    C -->|"Yes"| PRM["MCP Prompt (@mcp.prompt)"]
    C -->|"No"| SKL["Agent Skill (SKILL.md SOP)"]
```

---

## 4. AI-Shaped Tool Design & Context Budget

Before coding each tool, answer:
1. **Aggregation**: Should 3–4 REST/SQL calls be combined inside Python first (like `diagnose_stuck_or_failed_batches`) so the LLM doesn't waste turns?
2. **Context Budget**: What is the max row `limit` (e.g. `50`) so a tool never dumps 5,000 rows into the prompt?
3. **LLM-Friendly Docstrings**: Are exact enum values (`SUCCESS | FAILED | STUCK`) and date formats (`YYYY-MM-DD`) written clearly in the docstring?

---

## 5. Safety, Mutations & Human-in-the-Loop Gates

Classify every tool before implementation:

| Risk Level | Examples | Execution Policy |
| :--- | :--- | :--- |
| **Read-Only** | `get_daily_summary`, `check_grid_lock` | Auto-execute |
| **Low-Risk Audit Write** | `create_incident_ticket` | Auto-execute or log |
| **High-Impact Mutation** | `release_grid_lock`, `rerun_failed_trades` | **Pause at LangGraph `interrupt()` Approval Gate** |

> **Security Rule**: DB passwords, API keys, and OAuth tokens live inside the MCP Server's environment—never in prompts or tool arguments.

---

## 6. Extended Pre-Build Discovery (What Else to Collect)

Before writing code, collect these 4 operational details from your domain and platform teams:

1. **Data Volume & Latency Profile**:
   - Expected row counts per query (`50` vs `500,000`?), required filter/pagination parameters, and whether any operation takes `>5s` (requiring `ctx.report_progress` or async job IDs).
2. **Error Taxonomy & Idempotency Rules**:
   - Full list of domain error codes, **which ones are auto-recoverable vs. manual-only** (e.g., `MISSING_VOL_SURFACE` vs `INVALID_COUNTERPARTY`), and whether retrying a mutating tool twice is safe.
3. **Auth, RBAC & Audit Trail Requirements**:
   - Which user roles can run read-only vs. mutating tools? Does every mutation require an audit record (`ticket_id`, `actor`, `reason`)?
4. **Fallback & Degradation Behavior**:
   - What should the Agent do if an MCP server is unreachable, an API times out, or a query returns 0 rows? *(Never let the LLM guess missing numbers.)*

---

## 7. What to Avoid (6 Common Anti-Patterns)

| Anti-Pattern | Why It Fails | What to Do Instead |
| :--- | :--- | :--- |
| **1. The "Swagger Dump" Trap** | Exposing 40+ raw CRUD endpoints 1:1 overwhelms small/local LLMs and wastes turns. | Build **5–12 AI-shaped tools** per server that aggregate multi-step lookups in Python. |
| **2. Unbounded Payload Dumps** | Returning thousands of raw rows blows up context windows and causes hallucinations. | Enforce `limit` defaults, server-side filters, and compact summary objects. |
| **3. Unprotected Mutations** | Letting an LLM run destructive/state-changing tools autonomously risks bad writes. | Route mutating tools through a **LangGraph `interrupt()` Approval Gate**. |
| **4. Math or Secrets in Prompts** | LLMs miscalculate deltas/percentages; secrets in prompts leak across traces. | Compute math deterministically in Python/SQL; keep credentials in server env vars. |
| **5. `stdout` Pollution in `stdio`** | `print("debug")` in a `stdio` server corrupts JSON-RPC frames. | Log to `stderr` only and pass `show_banner=False` to FastMCP. |
| **6. Skipping Golden Evals** | Without ground-truth test cases, you can't tell if a model swap broke tool accuracy. | Collect **5–10 golden questions + expected answers** before coding. |

---

## 8. Pre-Build Design Worksheet

Use this worksheet with your team before building a new MCP + Agent system:

### A. Top 5 User Questions ("Jobs to Be Done")
1. *(Question 1 — e.g., "Why was today's batch slower than yesterday?")*
2. *(Question 2 — e.g., "Which trades failed and can we safely re-run them?")*

### B. MCP Server Boundaries
- **Server 1 (`...-mcp`)**: owns *(domain / data source)*
- **Server 2 (`...-mcp`)**: owns *(domain / data source)*

### C. Capability Map
| Capability | Primitive (`Tool` / `Resource` / `Prompt` / `Skill`) | Risk (`Read` / `Mutating`) | Max Output Limit |
| :--- | :--- | :--- | :--- |
| *(Example)* `list_failed_trades` | `Tool` | `Read` | `50` rows |
| *(Example)* `rerun_failed_trades` | `Tool` | `Mutating (HITL Gate)` | `100` trades |

### D. Transport & Agent Mode
- **Transport**: `[ ] stdio (local)` · `[ ] streamable-http (shared/remote)`
- **Orchestrator**: `[ ] LangGraph (workflows + HITL)` · `[ ] DeepAgent` · `[ ] Raw Host`

### E. Golden Eval Set (5 Ground-Truth Test Cases)
| Test Question | Expected Tool(s) | Expected Ground-Truth Answer |
| :--- | :--- | :--- |
| *(Example)* "Compare EOD_GREEKS_RISK DoD" | `compare_batch_dod` | `+1365s (+129.4%)`, `PRICING_VALUATION` |

<details>
<summary>Raw Markdown Template (Click to Copy)</summary>

```markdown
## System Name: ______________________

### 1. Top 5 User Questions ("Jobs to Be Done")
1. ...
2. ...

### 2. MCP Server Boundaries
- Server 1 (`...-mcp`): owns ...
- Server 2 (`...-mcp`): owns ...

### 3. Capability Map
| Capability | Primitive (Tool/Resource/Prompt/Skill) | Risk (Read/Mutating) | Max Output Limit |
| :--- | :--- | :--- | :--- |
| ... | ... | ... | ... |

### 4. Transport & Agent Mode
- Transport: [ ] stdio (local)  [ ] streamable-http (shared/remote)
- Orchestrator: [ ] LangGraph (workflows + HITL)  [ ] DeepAgent  [ ] Raw Host

### 5. Golden Eval Set (5 Ground-Truth Test Cases)
| Test Question | Expected Tool(s) | Expected Ground-Truth Answer |
| :--- | :--- | :--- |
| ... | ... | ... |
```

</details>
