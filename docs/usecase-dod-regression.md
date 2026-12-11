# Use Case: Day-over-Day (DoD) Regression & Bottleneck Analysis

This use case demonstrates how **LangGraph Skills + Local Knowledge + an AI-Shaped MCP Tool** work together to diagnose why a daily batch with a **constant `batch_name`** (`EOD_GREEKS_RISK`) slowed down compared to the previous business day.

---

## 1. The Business Problem

Every business day, `EOD_GREEKS_RISK` gets a new `batch_run_id` (`RUN-20261209-EOD_GREEKS_RISK-R1` → `RUN-20261210-EOD_GREEKS_RISK-R1`). Comparing runs across dates requires:
1. Matching the latest `run_version` for each date.
2. Computing duration deltas across all 6 sub-steps (`MARKET_DATA_LOAD` → `REPORT_PUBLISH`).
3. Checking whether the total duration breached the batch's SLA (35 minutes / `2100s`).

---

## 2. End-to-End Flow

```mermaid
sequenceDiagram
    autonumber
    actor Analyst
    participant Agent as LangGraph Orchestrator
    participant Risk as risk-batch-mcp
    participant API as FastAPI (/compare-dod)
    participant LLM as Ollama (qwen3:8b)

    Analyst->>Agent: "Compare EOD_GREEKS_RISK Day-over-Day..."
    Agent->>Agent: Load dod-regression-review.md + SLA Knowledge (2100s SLA)
    Agent->>LLM: Turn 1 (Skill + Knowledge + 14 tools)
    LLM-->>Agent: compare_batch_dod(batch_name="EOD_GREEKS_RISK")
    Agent->>Risk: call_tool("compare_batch_dod")
    Risk->>API: GET /api/v1/batches/compare-dod?batch_name=EOD_GREEKS_RISK
    API-->>Risk: 2420s vs 1055s (+1365s / +129.4%) + 6 step_deltas
    Risk-->>Agent: Payload + top_bottleneck_step (PRICING_VALUATION: 1740s vs 480s)
    Agent->>LLM: Turn 2 (synthesize table + SLA alert)
    LLM-->>Analyst: Formatted DoD table + root cause candidates
```

---

## 3. Files & Their Roles

| File | Role |
| :--- | :--- |
| `backend/app/routers/batches.py` | `compare_batch_day_over_day()` queries SQLite for the latest `run_version` per date and computes all 6 `StepDeltaOut` rows. |
| `mcp_server/server.py` | `compare_batch_dod()` wraps the REST endpoint and computes `top_bottleneck_step` in Python. |
| `agent_orchestrator/skills/dod-regression-review.md` | Instructs the LLM to quantify delta seconds/%, table all 6 sub-steps, and check `failed_trades_delta`. |
| `agent_orchestrator/knowledge.py` | Supplies the `EOD_GREEKS_RISK` 35-minute (`2100s`) SLA policy and `EQ_INDEX_EXOTIC` root-cause hints. |
