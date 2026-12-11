# Skill: Cross-System Self-Healing Remediation (Multi-Server MCP)

Use this SOP when diagnosing stuck/failed batches across **Risk Batches**, **Infra Ops**, and **Upstream Market Data**, and safely remediating what can be auto-recovered.

## Multi-Server Workflow Steps
1. **Diagnose Risk Batches** (`risk-batch-mcp`):
   - Call `diagnose_stuck_or_failed_batches` (omit `business_date` for today).
   - For any `PARTIAL_SUCCESS` batch (e.g., `RUN-20261210-EOD_VAR_CALC-R1`), call `list_batch_trades(batch_run_id=..., status="FAILED")` to inspect each trade's `failure_reason`.
2. **Check Infra & Upstream Feeds** (`infra-ops-mcp` + `market-data-mcp`):
   - If a batch is `STUCK` on a lock (e.g. `risk-grid-04`), call `check_grid_lock(lock_id="risk-grid-04")`.
   - Call `list_all_feed_statuses()` to verify which `failure_reason` codes are `auto_recoverable: true` (`MISSING_VOL_SURFACE`, `STALE_FX_RATE`) vs `auto_recoverable: false` (`INVALID_COUNTERPARTY`).
3. **Remediate Only What Is Safe** (Protected by LangGraph HITL Approval Gate):
   - Call `release_grid_lock` for orphaned locks.
   - Call `rerun_failed_trades` **only** for `trade_ids` whose `failure_reason` has `auto_recoverable: true` (skip `INVALID_COUNTERPARTY`!).
   - Call `create_incident_ticket` to record an audit trail for any remaining non-recoverable issue.
4. **Verify**:
   - Summarize what was fixed, what was skipped for manual action, and any incident ticket ID created.
