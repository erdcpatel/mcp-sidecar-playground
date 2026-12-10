from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import BatchRun, TradeExecution
from backend.app.schemas import TradeExecutionOut, TradeRerunRequest, TradeRerunResponse

router = APIRouter(prefix="/api/v1", tags=["trades"])


@router.get("/batches/{batch_run_id}/trades", response_model=list[TradeExecutionOut])
async def list_batch_trades(
    batch_run_id: str,
    status: Optional[str] = Query(default=None, description="Filter by SUCCESS, FAILED, or STUCK"),
    latest_only: bool = Query(default=True, description="Only return latest attempt_version per trade_id"),
    limit: int = Query(default=100, ge=1, le=500),
    db: AsyncSession = Depends(get_db),
):
    """List trade executions within a batch run, optionally filtering by status and latest version."""
    stmt = (
        select(TradeExecution)
        .where(TradeExecution.batch_run_id == batch_run_id)
        .order_by(TradeExecution.trade_id, TradeExecution.attempt_version.desc())
    )
    rows = list((await db.execute(stmt)).scalars().all())
    if not rows:
        raise HTTPException(status_code=404, detail=f"No trades found for batch_run_id={batch_run_id}")

    if latest_only:
        seen: set[str] = set()
        latest_rows: list[TradeExecution] = []
        for row in rows:
            if row.trade_id not in seen:
                seen.add(row.trade_id)
                latest_rows.append(row)
        rows = latest_rows

    if status is not None:
        rows = [r for r in rows if r.status == status]

    return rows[:limit]


@router.get("/trades/{trade_id}/history", response_model=list[TradeExecutionOut])
async def get_trade_history(
    trade_id: str,
    batch_run_id: Optional[str] = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """Return all execution attempts (v1, v2, ...) for a trade_id."""
    stmt = select(TradeExecution).where(TradeExecution.trade_id == trade_id)
    if batch_run_id is not None:
        stmt = stmt.where(TradeExecution.batch_run_id == batch_run_id)
    stmt = stmt.order_by(TradeExecution.executed_at.asc(), TradeExecution.attempt_version.asc())
    rows = list((await db.execute(stmt)).scalars().all())
    if not rows:
        raise HTTPException(status_code=404, detail=f"No executions found for trade_id={trade_id}")
    return rows


@router.post("/trades/rerun", response_model=TradeRerunResponse)
async def rerun_trades(payload: TradeRerunRequest, db: AsyncSession = Depends(get_db)):
    """Create a new versioned re-run attempt for failed/stuck trades in a batch run."""
    run = (
        await db.execute(select(BatchRun).where(BatchRun.batch_run_id == payload.batch_run_id))
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail=f"Batch run {payload.batch_run_id} not found")

    stmt = (
        select(TradeExecution)
        .where(TradeExecution.batch_run_id == payload.batch_run_id)
        .order_by(TradeExecution.trade_id, TradeExecution.attempt_version.desc())
    )
    all_execs = list((await db.execute(stmt)).scalars().all())

    latest_by_trade: dict[str, TradeExecution] = {}
    for ex in all_execs:
        if ex.trade_id not in latest_by_trade:
            latest_by_trade[ex.trade_id] = ex

    targets = []
    for trade_id, ex in latest_by_trade.items():
        if payload.trade_ids is not None and trade_id not in payload.trade_ids:
            continue
        if ex.status in ("FAILED", "STUCK"):
            targets.append(ex)

    if not targets:
        raise HTTPException(status_code=400, detail="No FAILED or STUCK trades matched for re-run")

    now = datetime.utcnow()
    new_execs: list[TradeExecution] = []
    for prev in targets:
        next_ver = prev.attempt_version + 1
        new_status = "SUCCESS" if payload.fix_failures else prev.status
        pv = round(prev.notional_usd * 0.015, 2) if new_status == "SUCCESS" else None
        var99 = round(abs(prev.notional_usd) * 0.012, 2) if new_status == "SUCCESS" else None
        new_ex = TradeExecution(
            execution_id=f"{prev.batch_run_id}-{prev.trade_id}-V{next_ver}",
            batch_run_id=prev.batch_run_id,
            step_id=prev.step_id,
            trade_id=prev.trade_id,
            attempt_version=next_ver,
            rerun_of_execution_id=prev.execution_id,
            rerun_trigger=payload.rerun_trigger,
            product=prev.product,
            book=prev.book,
            notional_usd=prev.notional_usd,
            status=new_status,
            failure_reason=None if new_status == "SUCCESS" else prev.failure_reason,
            error_detail=None if new_status == "SUCCESS" else prev.error_detail,
            pv_usd=pv,
            var_99_usd=var99,
            duration_ms=210,
            executed_at=now,
        )
        db.add(new_ex)
        new_execs.append(new_ex)
        latest_by_trade[prev.trade_id] = new_ex

    # Recalculate batch run trade counts
    ok_count = sum(1 for ex in latest_by_trade.values() if ex.status == "SUCCESS")
    fail_count = sum(1 for ex in latest_by_trade.values() if ex.status == "FAILED")
    stuck_count = sum(1 for ex in latest_by_trade.values() if ex.status == "STUCK")

    run.success_trades = ok_count
    run.failed_trades = fail_count
    run.stuck_trades = stuck_count
    if fail_count == 0 and stuck_count == 0:
        run.status = "COMPLETED"
        run.failure_reason = None
    elif ok_count > 0:
        run.status = "PARTIAL_SUCCESS"

    await db.commit()
    for ex in new_execs:
        await db.refresh(ex)

    return TradeRerunResponse(
        batch_run_id=run.batch_run_id,
        rerun_count=len(new_execs),
        new_executions=[TradeExecutionOut.model_validate(ex) for ex in new_execs],
        updated_batch_status=run.status,
        success_trades=run.success_trades,
        failed_trades=run.failed_trades,
    )
