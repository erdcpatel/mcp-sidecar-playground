# Supported Queries & Capabilities Reference

This reference lists the types of questions the **MCP Sidecar Playground** supports, the exact MCP tools/resources triggered behind the scenes, and sample prompts you can copy-paste into the chat window.

---

## Quick Capability Matrix

| Query Category | Example Question | Skill Loaded (LangGraph) | MCP Tool / Resource Used |
| :--- | :--- | :--- | :--- |
| **Cross-System Self-Healing (3 MCP Servers)** | *"Diagnose today's stuck `STRESS_TEST_CCAR` and failed `EOD_VAR_CALC`, check upstream grid locks and market data feeds, and remediate what is safe."* | `cross-system-remediation` | `diagnose_stuck_or_failed_batches`, `check_grid_lock`, `list_all_feed_statuses`, `release_grid_lock`, `rerun_failed_trades` |
| **Daily Cross-Batch Summary** | *"Summarize today's risk batches and highlight any stuck or failed runs."* | `stuck-batch-triage` | `get_daily_summary`, `diagnose_stuck_or_failed_batches` |
| **Historical Date Summary** | *"What was the batch summary on 2026-12-04?"* | `stuck-batch-triage` | `get_daily_summary(business_date="2026-12-04")` |
| **Batch Workflow Diagram** | *"Show me the workflow diagram for `RUN-20261210-STRESS_TEST_CCAR-R1` and where it is stuck."* | `workflow-visualization` | `get_batch_workflow_diagram` (renders live Mermaid SVG) |
| **Day-over-Day (DoD) Comparison** | *"Compare `EOD_GREEKS_RISK` Day-over-Day and find which sub-step slowed down."* | `dod-regression-review` | `compare_batch_dod` |
| **Full Batch Re-Run (`R1` → `R2` → `R3`)** | *"What happened to `STRESS_TEST_CCAR` on 2026-12-04? Compare all its run versions."* | `dod-regression-review` | `list_batch_runs`, `get_batch_detail` |
| **Sub-Step Bottleneck Drill-Down** | *"Show all 6 sub-steps and durations for `RUN-20261210-EOD_GREEKS_RISK-R1`."* | `stuck-batch-triage` | `get_batch_detail` |
| **Trade-Level Failure Drill-Down** | *"In `RUN-20261210-EOD_VAR_CALC-R1`, which trades are still failing?"* | `trade-rerun-remediation` | `list_batch_trades(status="FAILED")` |
| **Trade Version History (`v1` → `v2` → `v3`)** | *"Check the full version history of trade `TRD-IR0010` in `RUN-20261208-EOD_VAR_CALC-R1`."* | `trade-rerun-remediation` | `get_trade_history` |
| **Error Code & Runbook Lookup** | *"What does `GRID_WORKER_LOCK_TIMEOUT` mean and how do we fix it?"* | `stuck-batch-triage` | `risk://failure-codes` + `knowledge.py` |
| **Live Trade Re-Run (HITL Gate)** | *"Re-run the remaining failed trades in `RUN-20261210-EOD_VAR_CALC-R1`."* | `trade-rerun-remediation` | `rerun_failed_trades` (pauses for Approval in LangGraph) |

---

## Query Tips for Best Results with `qwen3:8b`

1. **Use `"today"` or omit the date for the latest data**: The database is seeded through `2026-12-10` (30 business days of history). Saying *"today"* automatically queries `2026-12-10`.
2. **Use exact `batch_name` or `batch_run_id` when known**:
   - Constant daily `batch_name` values: `EOD_VAR_CALC`, `EOD_GREEKS_RISK`, `INTRADAY_CREDIT_EXP`, `STRESS_TEST_CCAR`
   - Example `batch_run_id`: `RUN-20261210-STRESS_TEST_CCAR-R1`
3. **Ask for a "workflow diagram" or "pipeline"** when you want a visual Mermaid flowchart of the 6 sub-steps (`MARKET_DATA_LOAD` → `POSITION_SNAPSHOT` → `CURVE_CALIBRATION` → `PRICING_VALUATION` → `VAR_AGGREGATION` → `REPORT_PUBLISH`).
4. **Toggle `failure-codes` / `glossary` chips** in the top bar to see how attaching MCP Resources changes the model's domain explanations.
5. **Reset the database anytime** after testing mutating re-runs:
   ```bash
   python -m backend.scripts.seed_db
   ```

---

## Copy-Paste Prompt Pack

Use the copy button on any block below to test directly in the UI:

```text
Diagnose today's stuck STRESS_TEST_CCAR and failed EOD_VAR_CALC, check upstream grid locks and market data feeds, and remediate what is safe.
```

```text
Show me the workflow diagram for RUN-20261210-STRESS_TEST_CCAR-R1 and where it is stuck.
```

```text
Compare EOD_GREEKS_RISK Day-over-Day and find which sub-step slowed down.
```

```text
Check the full version history of trade TRD-IR0010 in RUN-20261208-EOD_VAR_CALC-R1.
```

```text
Release the orphaned lock risk-grid-04 and re-run only the auto-recoverable failed trades in RUN-20261210-EOD_VAR_CALC-R1.
```
