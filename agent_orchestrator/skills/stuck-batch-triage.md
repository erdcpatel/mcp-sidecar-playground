# Skill: Stuck & Failed Batch Triage

Use this SOP when investigating `STUCK`, `FAILED`, or `PARTIAL_SUCCESS` batch runs.

## Steps
1. Call `diagnose_stuck_or_failed_batches` (omit `business_date` if asking about today).
2. For each problem batch, inspect which of the 6 sub-steps (`MARKET_DATA_LOAD`, `POSITION_SNAPSHOT`, `CURVE_CALIBRATION`, `PRICING_VALUATION`, `VAR_AGGREGATION`, `REPORT_PUBLISH`) failed or stalled.
3. Check if a full-batch re-run (`run_version = 2` or `3`) already recovered the failure on the same `business_date` using `list_batch_runs`.
4. Recommend concrete remediation based on the error code (`GRID_WORKER_LOCK_TIMEOUT`, `CURVE_CALIBRATION_DIVERGED`, `MARKET_DATA_FEED_DOWN`).
