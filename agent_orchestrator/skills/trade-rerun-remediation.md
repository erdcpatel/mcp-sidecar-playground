# Skill: Trade Re-Run & Versioned Remediation

Use this SOP when drilling into failed trades, checking `v1 -> v2 -> v3` trade history, or triggering a trade re-run.

## Steps
1. Call `list_batch_trades(batch_run_id=..., status="FAILED")` to find failing trades.
2. Use `get_trade_history(trade_id=...)` to inspect prior `attempt_version` (`v1`, `v2`, `v3`) and `rerun_trigger` (`INITIAL`, `AUTO_RETRY`, `MANUAL_PATCH`).
3. Before calling `rerun_failed_trades` (a mutating action), clearly state which `batch_run_id` and trades will be re-run—the LangGraph Approval Gate will pause for human confirmation.
