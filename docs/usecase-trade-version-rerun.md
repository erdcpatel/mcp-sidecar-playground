# Use Case: Trade-Level Versioned Re-Runs (v1 → v2 → v3) & HITL Gate

This use case demonstrates **immutable trade-execution versioning** and **LangGraph Human-in-the-Loop (`interrupt()`) safety** when inspecting failed trades and triggering a manual patch re-run.

---

## 1. How Versioning Works

- **Batch-Level Re-Run (`run_version`: `R1` → `R2` → `R3`)**: Re-executes the entire batch when an upstream step like `CURVE_CALIBRATION` fails (e.g., `STRESS_TEST_CCAR` on `2026-12-04`).
- **Trade-Level Re-Run (`attempt_version`: `V1` → `V2` → `V3`)**: Re-executes only failed trades inside an existing `batch_run_id` while preserving every prior attempt (`rerun_of_execution_id` + `rerun_trigger`: `INITIAL`, `AUTO_RETRY`, `MANUAL_PATCH`).

---

## 2. End-to-End Flow

```mermaid
sequenceDiagram
    autonumber
    actor Analyst
    participant UI as React UI
    participant Agent as LangGraph Orchestrator
    participant Risk as risk-batch-mcp
    participant API as FastAPI (/trades/rerun)

    Analyst->>UI: "Re-run failed trades in RUN-20261210-EOD_VAR_CALC-R1"
    UI->>Agent: POST /api/v1/chat/stream
    Agent->>Agent: Load trade-rerun-remediation.md
    Agent->>Risk: list_batch_trades(status="FAILED")
    Risk-->>Agent: 3 failed trades (TRD-IR0052, TRD-IR0063, TRD-IR0071)
    Agent->>Agent: approval_gate -> interrupt()
    Agent-->>UI: approval_required card (Approve & Execute / Reject)
    Analyst->>UI: Click "Approve & Execute"
    UI->>Agent: POST /api/v1/chat/approve (approved=true)
    Agent->>Risk: rerun_failed_trades(...)
    Risk->>API: POST /api/v1/trades/rerun
    API-->>Risk: Creates V2 rows & flips batch status to COMPLETED (80/80)
    Agent-->>UI: Final summary + updated Risk Data tab
```

---

## 3. Ground-Truth Examples in the Seeded Data

- **Multi-Attempt Trade History (`2026-12-08`)**: `TRD-IR0010` in `RUN-20261208-EOD_VAR_CALC-R1` shows `V1` (`INITIAL`, `FAILED`, `PRICING_TIMEOUT`) → `V2` (`AUTO_RETRY`, `FAILED`, `STALE_FX_RATE`) → `V3` (`MANUAL_PATCH`, `SUCCESS`).
- **Partial-Success Recovery (`2026-12-10`)**: `RUN-20261210-EOD_VAR_CALC-R1` starts with `77/80` OK (`5` recovered in `V2`, `3` remaining `FAILED`). Approving `rerun_failed_trades` creates `V2` rows for the remaining 3 trades and updates the batch to `COMPLETED`.
