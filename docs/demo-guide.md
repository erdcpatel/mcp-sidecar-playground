# Demo & Validation Guide

Use this script to demo the **MCP Sidecar Playground** live with a 100% local LLM (`qwen3:8b`) and verify every answer against the seeded SQLite database (`30` business days, `123` batch runs, `4,913` trade executions). For the full catalog of supported question types, see [supported-queries.md](supported-queries.md).

---

## 1. Pre-Demo Checklist

```bash
# 1. Reset to deterministic seed data
/Users/dhavalpatel/workspace/venv/py313/bin/python -m backend.scripts.seed_db

# 2. Ensure Ollama is running with qwen3:8b
ollama serve &
ollama list   # confirm qwen3:8b is present

# 3. Build React UI (if you edited frontend/)
cd frontend && npm run build && cd ..

# 4. Start FastAPI (serves both API + React UI at http://localhost:8000)
/Users/dhavalpatel/workspace/venv/py313/bin/uvicorn backend.app.main:app --port 8000
```

Open **http://localhost:8000/**.

---

## 2. Demo Script (5 Queries + Expected Ground Truth)

### Scene 1: Cross-Batch Triage (`2026-12-10`)
- **Prompt**: *"Summarize today's risk batches and highlight any stuck or failed runs."*
- **What to point out in Live Trace**: `mcp_connect` → `tools_list` (9 tools) → `resource_read` (`risk://failure-codes`) → `get_daily_summary` + `diagnose_stuck_or_failed_batches`.
- **Expected numbers**: `5` runs (`2` `COMPLETED`, `1` `PARTIAL_SUCCESS`, `1` `FAILED`, `1` `STUCK`), `240` trades (`193` OK, `43` failed, `4` stuck).

### Scene 2: Visual Workflow Diagram (Where Is It Stuck?)
- **Prompt**: *"Show me the workflow diagram for RUN-20261210-STRESS_TEST_CCAR-R1 and where it is stuck."*
- **What to point out**: FastMCP's `get_batch_workflow_diagram` generates a deterministic Mermaid flowchart rendered live as a color-coded SVG in the chat bubble (`1..4` green `COMPLETED`, `5. VAR_AGGREGATION` purple `STUCK` with `GRID_WORKER_LOCK_TIMEOUT`, `6. REPORT_PUBLISH` dashed `SKIPPED`).
- **Cross-check**: Open the **Risk Data** tab and click `STRESS_TEST_CCAR` to expand the 6-step pipeline.

### Scene 3: Day-over-Day (DoD) Regression
- **Prompt**: *"Compare EOD_GREEKS_RISK Day-over-Day and find which sub-step slowed down."*
- **Expected numbers**: `2,420s` (`2026-12-10`) vs `1,055s` (`2026-12-09`) — **`+1,365s` (`+129.4%`)**, bottleneck in `PRICING_VALUATION` (`1,740s`).

### Scene 4: Multi-Version Trade & Batch Re-Runs
- **Prompt A**: *"Check the full version history of trade TRD-IR0010 in RUN-20261208-EOD_VAR_CALC-R1."*
  - **Expected**: `v1` (`INITIAL`, `FAILED`, `PRICING_TIMEOUT`) → `v2` (`AUTO_RETRY`, `FAILED`, `STALE_FX_RATE`) → `v3` (`MANUAL_PATCH`, `SUCCESS`).
- **Prompt B**: *"What happened to STRESS_TEST_CCAR on 2026-12-04? Compare all its run versions."*
  - **Expected**: `R1` (`FAILED` at step 1 `MARKET_DATA_FEED_DOWN`) → `R2` (`PARTIAL_SUCCESS`, `38/40`) → `R3` (`COMPLETED`, `40/40`).

### Scene 5: Live Mutation + Transport Switch
- **Prompt**: *"Re-run the 3 remaining failed trades in RUN-20261210-EOD_VAR_CALC-R1."*
- **Expected**: `EOD_VAR_CALC` flips from `PARTIAL_SUCCESS` to `COMPLETED` (`80/80` OK) in the **Risk Data** tab.
- **Transport Switch**: Start FastMCP HTTP in a second terminal (`python -m mcp_server.server --transport streamable-http`), toggle **Transport → `streamable-http`** in the header, and re-run Scene 1.
