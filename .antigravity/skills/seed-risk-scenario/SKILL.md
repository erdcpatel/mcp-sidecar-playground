---
name: seed-risk-scenario
description: Add or modify deterministic daily batch finance risk scenarios in the SQLite seed generator.
---

# Seed a New Risk Scenario

Follow these steps when adding a new batch or trade-level failure/re-run scenario:

1. **Inspect Existing Entities** in `backend/app/models.py`:
   - `BatchDefinition`: Constant `batch_name`, `product_line`, `sla_minutes`.
   - `BatchRun`: Unique `batch_run_id`, `business_date`, `run_version` (increment for full batch re-runs).
   - `BatchStep`: Ordered steps `1..6` (`MARKET_DATA_LOAD`, `POSITION_SNAPSHOT`, `CURVE_CALIBRATION`, `PRICING_VALUATION`, `VAR_AGGREGATION`, `REPORT_PUBLISH`).
   - `TradeExecution`: Individual trade outcomes with `attempt_version` (`1, 2, ...`) and `rerun_of_execution_id` for trade-level re-runs.
2. **Keep Seeding Deterministic**:
   - Edit `backend/scripts/seed_db.py` using fixed random seeds (`random.Random(42)`) and relative dates anchored to a reference date or `BUSINESS_DATES`.
   - Ensure `total_trades == success_trades + failed_trades` (plus any stuck/skipped trades if applicable) and step counts align with trade rows.
3. **Re-seed & Test**:
   - Run `/Users/dhavalpatel/workspace/venv/py313/bin/python -m backend.scripts.seed_db`
   - Run `/Users/dhavalpatel/workspace/venv/py313/bin/pytest -v`
