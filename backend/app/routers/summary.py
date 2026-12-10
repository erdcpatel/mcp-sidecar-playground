from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.database import get_db
from backend.app.models import BatchDefinition, BatchRun
from backend.app.schemas import BatchDefinitionOut, BatchRunOut, DailySummaryOut

router = APIRouter(prefix="/api/v1", tags=["summary"])


@router.get("/definitions", response_model=list[BatchDefinitionOut])
async def list_batch_definitions(db: AsyncSession = Depends(get_db)):
    """Return all static daily batch definitions."""
    result = await db.execute(select(BatchDefinition).order_by(BatchDefinition.batch_name))
    return result.scalars().all()


@router.get("/summary", response_model=DailySummaryOut)
async def get_daily_summary(
    business_date: Optional[date] = Query(default=None, description="Defaults to latest business date in DB"),
    db: AsyncSession = Depends(get_db),
):
    """Aggregate status, trade counts, and average duration across all batches for a business date."""
    target_date = business_date
    if target_date is None:
        latest = await db.execute(select(func.max(BatchRun.business_date)))
        target_date = latest.scalar_one_or_none() or date.today()

    result = await db.execute(
        select(BatchRun)
        .where(BatchRun.business_date == target_date)
        .order_by(BatchRun.started_at, BatchRun.run_version)
    )
    runs = list(result.scalars().all())

    total_runs = len(runs)
    avg_dur = round(sum(r.duration_sec for r in runs) / total_runs, 2) if total_runs else 0.0

    return DailySummaryOut(
        business_date=target_date,
        total_runs=total_runs,
        completed_runs=sum(1 for r in runs if r.status == "COMPLETED"),
        partial_success_runs=sum(1 for r in runs if r.status == "PARTIAL_SUCCESS"),
        failed_runs=sum(1 for r in runs if r.status == "FAILED"),
        stuck_runs=sum(1 for r in runs if r.status == "STUCK"),
        total_trades=sum(r.total_trades for r in runs),
        success_trades=sum(r.success_trades for r in runs),
        failed_trades=sum(r.failed_trades for r in runs),
        stuck_trades=sum(r.stuck_trades for r in runs),
        avg_duration_sec=avg_dur,
        runs=[BatchRunOut.model_validate(r) for r in runs],
    )
