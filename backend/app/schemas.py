from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class BatchDefinitionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    batch_name: str
    product_line: str
    description: str
    sla_minutes: int
    owner_team: str


class BatchStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    step_id: str
    batch_run_id: str
    step_order: int
    step_name: str
    status: str
    started_at: datetime
    ended_at: Optional[datetime]
    duration_sec: int
    trades_processed: int
    trades_failed: int
    error_code: Optional[str]
    error_message: Optional[str]


class BatchRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    batch_run_id: str
    batch_name: str
    business_date: date
    run_version: int
    rerun_reason: Optional[str]
    status: str
    started_at: datetime
    ended_at: Optional[datetime]
    duration_sec: int
    total_trades: int
    success_trades: int
    failed_trades: int
    stuck_trades: int
    failure_reason: Optional[str]


class BatchRunDetailOut(BatchRunOut):
    definition: BatchDefinitionOut
    steps: list[BatchStepOut]


class TradeExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    execution_id: str
    batch_run_id: str
    step_id: str
    trade_id: str
    attempt_version: int
    rerun_of_execution_id: Optional[str]
    rerun_trigger: str
    product: str
    book: str
    notional_usd: float
    status: str
    failure_reason: Optional[str]
    error_detail: Optional[str]
    pv_usd: Optional[float]
    var_99_usd: Optional[float]
    duration_ms: int
    executed_at: datetime


class TradeRerunRequest(BaseModel):
    batch_run_id: str
    trade_ids: Optional[list[str]] = None
    rerun_trigger: str = "MANUAL_PATCH"
    fix_failures: bool = True


class TradeRerunResponse(BaseModel):
    batch_run_id: str
    rerun_count: int
    new_executions: list[TradeExecutionOut]
    updated_batch_status: str
    success_trades: int
    failed_trades: int


class DailySummaryOut(BaseModel):
    business_date: date
    total_runs: int
    completed_runs: int
    partial_success_runs: int
    failed_runs: int
    stuck_runs: int
    total_trades: int
    success_trades: int
    failed_trades: int
    stuck_trades: int
    avg_duration_sec: float
    runs: list[BatchRunOut]


class StepDeltaOut(BaseModel):
    step_name: str
    step_order: int
    current_duration_sec: int
    previous_duration_sec: int
    delta_sec: int
    pct_change: Optional[float]
    current_status: str
    previous_status: str


class BatchDoDComparisonOut(BaseModel):
    batch_name: str
    current_date: date
    previous_date: date
    current_run: BatchRunOut
    previous_run: BatchRunOut
    duration_delta_sec: int
    duration_pct_change: Optional[float]
    failed_trades_delta: int
    step_deltas: list[StepDeltaOut]
