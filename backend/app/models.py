from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


class BatchDefinition(Base):
    """Static metadata for a daily risk batch job (constant batch_name across days)."""

    __tablename__ = "batch_definitions"

    batch_name: Mapped[str] = mapped_column(String(64), primary_key=True)
    product_line: Mapped[str] = mapped_column(String(64), index=True)
    description: Mapped[str] = mapped_column(Text)
    sla_minutes: Mapped[int] = mapped_column(Integer)
    owner_team: Mapped[str] = mapped_column(String(64))

    runs: Mapped[list["BatchRun"]] = relationship(back_populates="definition", cascade="all, delete-orphan")


class BatchRun(Base):
    """A single execution of a daily batch (unique batch_run_id per run & re-run)."""

    __tablename__ = "batch_runs"

    batch_run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    batch_name: Mapped[str] = mapped_column(ForeignKey("batch_definitions.batch_name"), index=True)
    business_date: Mapped[date] = mapped_column(Date, index=True)
    run_version: Mapped[int] = mapped_column(Integer, default=1)
    rerun_reason: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    status: Mapped[str] = mapped_column(String(32), index=True)  # COMPLETED, PARTIAL_SUCCESS, FAILED, STUCK
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_sec: Mapped[int] = mapped_column(Integer)
    total_trades: Mapped[int] = mapped_column(Integer)
    success_trades: Mapped[int] = mapped_column(Integer)
    failed_trades: Mapped[int] = mapped_column(Integer)
    stuck_trades: Mapped[int] = mapped_column(Integer, default=0)
    failure_reason: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)

    definition: Mapped["BatchDefinition"] = relationship(back_populates="runs")
    steps: Mapped[list["BatchStep"]] = relationship(
        back_populates="batch_run",
        cascade="all, delete-orphan",
        order_by="BatchStep.step_order",
    )
    trades: Mapped[list["TradeExecution"]] = relationship(
        back_populates="batch_run",
        cascade="all, delete-orphan",
    )


class BatchStep(Base):
    """Ordered sub-step within a batch run (e.g. MARKET_DATA_LOAD -> PRICING_VALUATION)."""

    __tablename__ = "batch_steps"

    step_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    batch_run_id: Mapped[str] = mapped_column(ForeignKey("batch_runs.batch_run_id"), index=True)
    step_order: Mapped[int] = mapped_column(Integer)
    step_name: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32))  # COMPLETED, FAILED, STUCK, SKIPPED
    started_at: Mapped[datetime] = mapped_column(DateTime)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    duration_sec: Mapped[int] = mapped_column(Integer)
    trades_processed: Mapped[int] = mapped_column(Integer, default=0)
    trades_failed: Mapped[int] = mapped_column(Integer, default=0)
    error_code: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    batch_run: Mapped["BatchRun"] = relationship(back_populates="steps")
    trades: Mapped[list["TradeExecution"]] = relationship(back_populates="step")


class TradeExecution(Base):
    """Trade-level calculation outcome within a batch step, supporting versioned re-runs."""

    __tablename__ = "trade_executions"

    execution_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    batch_run_id: Mapped[str] = mapped_column(ForeignKey("batch_runs.batch_run_id"), index=True)
    step_id: Mapped[str] = mapped_column(ForeignKey("batch_steps.step_id"), index=True)
    trade_id: Mapped[str] = mapped_column(String(32), index=True)
    attempt_version: Mapped[int] = mapped_column(Integer, default=1)
    rerun_of_execution_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("trade_executions.execution_id"), nullable=True
    )
    rerun_trigger: Mapped[str] = mapped_column(String(32), default="INITIAL")  # INITIAL, AUTO_RETRY, MANUAL_PATCH
    product: Mapped[str] = mapped_column(String(64), index=True)
    book: Mapped[str] = mapped_column(String(64))
    notional_usd: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(32), index=True)  # SUCCESS, FAILED, STUCK
    failure_reason: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    error_detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pv_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    var_99_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[int] = mapped_column(Integer)
    executed_at: Mapped[datetime] = mapped_column(DateTime)

    batch_run: Mapped["BatchRun"] = relationship(back_populates="trades")
    step: Mapped["BatchStep"] = relationship(back_populates="trades")
