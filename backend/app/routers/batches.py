from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.database import get_db
from backend.app.models import BatchDefinition, BatchRun, BatchStep
from backend.app.schemas import (
    BatchDoDComparisonOut,
    BatchRunDetailOut,
    BatchRunOut,
    BatchStepOut,
    StepDeltaOut,
)

router = APIRouter(prefix="/api/v1/batches", tags=["batches"])


@router.get("", response_model=list[BatchRunOut])
async def list_batch_runs(
    business_date: Optional[date] = Query(default=None),
    batch_name: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    product_line: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
):
    """List batch runs with optional filters for date, batch_name, status, and product_line."""
    stmt = select(BatchRun).join(BatchDefinition)
    if business_date is not None:
        stmt = stmt.where(BatchRun.business_date == business_date)
    if batch_name is not None:
        stmt = stmt.where(BatchRun.batch_name == batch_name)
    if status is not None:
        stmt = stmt.where(BatchRun.status == status)
    if product_line is not None:
        stmt = stmt.where(BatchDefinition.product_line == product_line)

    stmt = stmt.order_by(BatchRun.business_date.desc(), BatchRun.started_at.desc(), BatchRun.run_version.desc()).limit(
        limit
    )
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/compare-dod", response_model=BatchDoDComparisonOut)
async def compare_batch_day_over_day(
    batch_name: str = Query(..., description="Constant daily batch name, e.g. EOD_GREEKS_RISK"),
    current_date: Optional[date] = Query(default=None, description="Defaults to latest run date for this batch"),
    previous_date: Optional[date] = Query(default=None, description="Defaults to prior run date before current_date"),
    db: AsyncSession = Depends(get_db),
):
    """Compare two business dates for the same batch_name, including step-by-step duration deltas."""
    stmt = (
        select(BatchRun)
        .options(selectinload(BatchRun.steps))
        .where(BatchRun.batch_name == batch_name)
        .order_by(BatchRun.business_date.desc(), BatchRun.run_version.desc())
    )
    all_runs = list((await db.execute(stmt)).scalars().all())
    if not all_runs:
        raise HTTPException(status_code=404, detail=f"No runs found for batch_name={batch_name}")

    # Pick latest run_version per business_date
    by_date: dict[date, BatchRun] = {}
    for run in all_runs:
        if run.business_date not in by_date:
            by_date[run.business_date] = run

    sorted_dates = sorted(by_date.keys(), reverse=True)
    cur_dt = current_date or sorted_dates[0]
    if cur_dt not in by_date:
        raise HTTPException(status_code=404, detail=f"No run found for {batch_name} on {cur_dt}")

    if previous_date is not None:
        prev_dt = previous_date
    else:
        earlier = [d for d in sorted_dates if d < cur_dt]
        if not earlier:
            raise HTTPException(status_code=404, detail=f"No prior run found before {cur_dt} for {batch_name}")
        prev_dt = earlier[0]

    if prev_dt not in by_date:
        raise HTTPException(status_code=404, detail=f"No run found for {batch_name} on {prev_dt}")

    cur_run = by_date[cur_dt]
    prev_run = by_date[prev_dt]

    cur_steps = {s.step_name: s for s in cur_run.steps}
    prev_steps = {s.step_name: s for s in prev_run.steps}

    step_deltas: list[StepDeltaOut] = []
    for step in sorted(cur_run.steps, key=lambda s: s.step_order):
        prev_s = prev_steps.get(step.step_name)
        prev_dur = prev_s.duration_sec if prev_s else 0
        delta = step.duration_sec - prev_dur
        pct = round((delta / prev_dur) * 100.0, 1) if prev_dur > 0 else None
        step_deltas.append(
            StepDeltaOut(
                step_name=step.step_name,
                step_order=step.step_order,
                current_duration_sec=step.duration_sec,
                previous_duration_sec=prev_dur,
                delta_sec=delta,
                pct_change=pct,
                current_status=step.status,
                previous_status=prev_s.status if prev_s else "N/A",
            )
        )

    dur_delta = cur_run.duration_sec - prev_run.duration_sec
    dur_pct = round((dur_delta / prev_run.duration_sec) * 100.0, 1) if prev_run.duration_sec > 0 else None

    return BatchDoDComparisonOut(
        batch_name=batch_name,
        current_date=cur_dt,
        previous_date=prev_dt,
        current_run=BatchRunOut.model_validate(cur_run),
        previous_run=BatchRunOut.model_validate(prev_run),
        duration_delta_sec=dur_delta,
        duration_pct_change=dur_pct,
        failed_trades_delta=cur_run.failed_trades - prev_run.failed_trades,
        step_deltas=step_deltas,
    )


@router.get("/{batch_run_id}", response_model=BatchRunDetailOut)
async def get_batch_run_detail(batch_run_id: str, db: AsyncSession = Depends(get_db)):
    """Return full details for a batch run including its definition and ordered sub-steps."""
    stmt = (
        select(BatchRun)
        .options(selectinload(BatchRun.definition), selectinload(BatchRun.steps))
        .where(BatchRun.batch_run_id == batch_run_id)
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail=f"Batch run {batch_run_id} not found")
    return run


@router.get("/{batch_run_id}/steps", response_model=list[BatchStepOut])
async def get_batch_steps(batch_run_id: str, db: AsyncSession = Depends(get_db)):
    """Return ordered sub-steps for a batch run."""
    stmt = select(BatchStep).where(BatchStep.batch_run_id == batch_run_id).order_by(BatchStep.step_order)
    steps = list((await db.execute(stmt)).scalars().all())
    if not steps:
        raise HTTPException(status_code=404, detail=f"No steps found for batch_run_id={batch_run_id}")
    return steps
