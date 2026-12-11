# Demo & Validation Guide

Use this script to demo the **MCP Sidecar Playground** live with a 100% local LLM (`qwen3:8b`) and verify every answer against the seeded SQLite database (`30` business days, `123` batch runs, `4,913` trade executions). For the full catalog of supported question types, see [supported-queries.md](supported-queries.md).

---

## 1. Pre-Demo Checklist

```bash
# 1. Reset to deterministic seed data
python -m backend.scripts.seed_db

# 2. Ensure Ollama is running with qwen3:8b
ollama serve &
ollama list   # confirm qwen3:8b is present

# 3. Build React UI (if you edited frontend/)
cd frontend && npm run build && cd ..

# 4. Start FastAPI (serves both API + React UI at http://localhost:8000)
uvicorn backend.app.main:app --port 8000
```

Open **http://localhost:8000/**.

---

## 2. Demo Script (5 Queries + Expected Ground Truth)

### Scene 1: Cross-Batch Triage (`2026-12-10`)
- **Prompt**: *"Summarize today's risk batches and highlight any stuck or failed runs."*
- **What to point out in Live Trace**: `mcp_connect` (`langgraph`) → `tools_list` (14 tools across 3 MCP servers) → `skill_loaded` (`stuck-batch-triage`) → `knowledge_hit` → `get_daily_summary` + `diagnose_stuck_or_failed_batches`.
- **Expected numbers**: `5` runs (`2` `COMPLETED`, `1` `PARTIAL_SUCCESS`, `1` `FAILED`, `1` `STUCK`), `240` trades (`193` OK, `43` failed, `4` stuck).

### Scene 2: Visual Workflow Diagram (Where Is It Stuck?)
- **Prompt**: *"Show me the workflow diagram for RUN-20261210-STRESS_TEST_CCAR-R1 and where it is stuck."*
- **What to point out**: `skill_loaded` (`workflow-visualization`) + `knowledge_hit` (`GRID_WORKER_LOCK_TIMEOUT` post-mortem). FastMCP's `get_batch_workflow_diagram` generates a Mermaid flowchart rendered live as a color-coded SVG in the chat bubble:
  - **Green** = `COMPLETED` · **Red** = `FAILED` · **Purple** = `STUCK` (with error code) · **Dashed Gray** = `SKIPPED`
- **Cross-check**: Open the **Risk Data** tab and click `STRESS_TEST_CCAR` to expand the 6-step pipeline.

### Scene 3: Day-over-Day (DoD) Regression
- **Prompt**: *"Compare EOD_GREEKS_RISK Day-over-Day and find which sub-step slowed down."*
- **What to point out**: `skill_loaded` (`dod-regression-review`) + `knowledge_hit` (`SLA & Bottleneck Guide` noting the 35m SLA).
- **Expected numbers**: `2,420s` (`2026-12-10`) vs `1,055s` (`2026-12-09`) — **`+1,365s` (`+129.4%`)**, bottleneck in `PRICING_VALUATION` (`1,740s`).

### Scene 4: Multi-Version Trade & Batch Re-Runs
- **Prompt A**: *"Check the full version history of trade TRD-IR0010 in RUN-20261208-EOD_VAR_CALC-R1."*
  - **Expected**: `v1` (`INITIAL`, `FAILED`, `PRICING_TIMEOUT`) → `v2` (`AUTO_RETRY`, `FAILED`, `STALE_FX_RATE`) → `v3` (`MANUAL_PATCH`, `SUCCESS`).
- **Prompt B**: *"What happened to STRESS_TEST_CCAR on 2026-12-04? Compare all its run versions."*
  - **Expected**: `R1` (`FAILED` at step 1 `MARKET_DATA_FEED_DOWN`) → `R2` (`PARTIAL_SUCCESS`, `38/40`) → `R3` (`COMPLETED`, `40/40`).

### Scene 6: Multi-Server Self-Healing (3 MCP Servers + HITL Gate)
- **Doc**: See [usecase-multi-server-self-healing.md](usecase-multi-server-self-healing.md) for the full sequence diagram and file breakdown.
- **Prompt**: *"Diagnose today's stuck STRESS_TEST_CCAR and failed EOD_VAR_CALC, check upstream grid locks and market data feeds, and remediate what is safe."*
- **What to point out**: `skill_loaded` (`cross-system-remediation`) → agent calls tools across **all 3 MCP servers** (`risk-batch-mcp`, `infra-ops-mcp`, `market-data-mcp`) → pauses at `approval_gate` before releasing `risk-grid-04` or re-running safe trades.

### Scene 5: Human-in-the-Loop Approval Gate + Mode & Transport Switch
- **Prompt**: *"Re-run the remaining failed trades in RUN-20261210-EOD_VAR_CALC-R1."*
- **What to point out**: In **LangGraph** mode, execution pauses at `approval_gate` (`interrupt()`) and displays the **Human-in-the-Loop Approval Required** card (`TRD-IR0052`, `TRD-IR0063`, `TRD-IR0071`). Click **Approve & Execute** (or **Reject**).
- **Expected**: On approval, `EOD_VAR_CALC` flips from `PARTIAL_SUCCESS` to `COMPLETED` (`80/80` OK) in the **Risk Data** tab.
- **Mode & Transport Switch**: Switch **Agent** between `LangGraph`, `DeepAgent`, and `Raw Host`, or start FastMCP HTTP (`python -m mcp_server.server --transport streamable-http`) and toggle **Transport → `streamable-http`**.
