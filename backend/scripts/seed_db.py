import asyncio
import random
from datetime import date, datetime, time, timedelta

from sqlalchemy import delete

from backend.app.database import Base, create_engine_and_session
from backend.app.models import BatchDefinition, BatchRun, BatchStep, TradeExecution

STEP_NAMES = [
    "MARKET_DATA_LOAD",
    "POSITION_SNAPSHOT",
    "CURVE_CALIBRATION",
    "PRICING_VALUATION",
    "VAR_AGGREGATION",
    "REPORT_PUBLISH",
]

BATCH_DEFINITIONS = [
    {
        "batch_name": "EOD_VAR_CALC",
        "product_line": "IR_SWAPS",
        "description": "End-of-day Value-at-Risk (99% 10-day) across Interest Rate Swaps and Cross-Currency books.",
        "sla_minutes": 45,
        "owner_team": "Market Risk Core",
    },
    {
        "batch_name": "EOD_GREEKS_RISK",
        "product_line": "EQ_OPTIONS",
        "description": "End-of-day Delta, Gamma, Vega, and Theta sensitivities for Equity Options.",
        "sla_minutes": 35,
        "owner_team": "Equity Derivatives Risk",
    },
    {
        "batch_name": "INTRADAY_CREDIT_EXP",
        "product_line": "CREDIT_CDS",
        "description": "Intraday Counterparty Credit Exposure (PFE / CVA) for CDS and Credit Linked Notes.",
        "sla_minutes": 25,
        "owner_team": "Counterparty Risk",
    },
    {
        "batch_name": "STRESS_TEST_CCAR",
        "product_line": "FX_FORWARDS",
        "description": "Daily CCAR/Macro Stress Scenarios across FX Forwards and Commodities.",
        "sla_minutes": 60,
        "owner_team": "Enterprise Stress Testing",
    },
]

FAILURE_REASONS = [
    ("MISSING_VOL_SURFACE", "Volatility surface point missing for tenor 5Y/10Y"),
    ("STALE_FX_RATE", "WM/Reuters 4PM fixing older than 180s threshold"),
    ("PRICING_TIMEOUT", "Monte Carlo path valuation exceeded 30000ms limit"),
    ("INVALID_COUNTERPARTY", "Counterparty LEI mapping missing in reference master"),
]

BOOKS_BY_PRODUCT = {
    "IR_SWAPS": ["IRS_USD_MAIN", "IRS_EUR_SWAP", "XCCY_G10"],
    "EQ_OPTIONS": ["EQ_SPX_FLOW", "EQ_TECH_VOL", "EQ_INDEX_EXOTIC"],
    "CREDIT_CDS": ["CDS_IG_CORP", "CDS_HY_INDEX", "CVA_DESK_A"],
    "FX_FORWARDS": ["FX_G10_FWD", "FX_EM_NDF", "CMDTY_ENERGY"],
}


def _business_dates(end_date: date, count: int) -> list[date]:
    days: list[date] = []
    cur = end_date
    while len(days) < count:
        if cur.weekday() < 5:
            days.append(cur)
        cur -= timedelta(days=1)
    return list(reversed(days))


def _build_steps(
    batch_run_id: str,
    started_at: datetime,
    step_durations: list[int],
    total_trades: int,
    failed_step_idx: int | None = None,
    failed_status: str = "FAILED",
    failed_trades_count: int = 0,
    error_code: str | None = None,
    error_message: str | None = None,
) -> list[BatchStep]:
    steps: list[BatchStep] = []
    cursor = started_at
    for idx, name in enumerate(STEP_NAMES, start=1):
        step_id = f"{batch_run_id}-S{idx}"
        dur = step_durations[idx - 1]
        if failed_step_idx is not None and idx > failed_step_idx and failed_status in ("FAILED", "STUCK"):
            steps.append(
                BatchStep(
                    step_id=step_id,
                    batch_run_id=batch_run_id,
                    step_order=idx,
                    step_name=name,
                    status="SKIPPED",
                    started_at=cursor,
                    ended_at=None,
                    duration_sec=0,
                    trades_processed=0,
                    trades_failed=0,
                    error_code=None,
                    error_message=None,
                )
            )
            continue

        is_failed_step = failed_step_idx == idx
        step_status = failed_status if is_failed_step else "COMPLETED"
        end_dt = None if (is_failed_step and failed_status == "STUCK") else cursor + timedelta(seconds=dur)
        steps.append(
            BatchStep(
                step_id=step_id,
                batch_run_id=batch_run_id,
                step_order=idx,
                step_name=name,
                status=step_status,
                started_at=cursor,
                ended_at=end_dt,
                duration_sec=dur,
                trades_processed=total_trades if idx >= 2 else 0,
                trades_failed=failed_trades_count if is_failed_step else 0,
                error_code=error_code if is_failed_step else None,
                error_message=error_message if is_failed_step else None,
            )
        )
        cursor = cursor + timedelta(seconds=dur)
    return steps


def _build_trades(
    rng: random.Random,
    batch_run_id: str,
    pricing_step_id: str,
    product: str,
    total_trades: int,
    failed_indices: set[int],
    rerun_fixed_indices: set[int],
    stuck_indices: set[int],
    executed_at: datetime,
) -> tuple[list[TradeExecution], int, int, int]:
    trades: list[TradeExecution] = []
    books = BOOKS_BY_PRODUCT[product]
    success_count = 0
    failed_count = 0
    stuck_count = 0

    for i in range(1, total_trades + 1):
        trade_id = f"TRD-{product[:2]}{i:04d}"
        book = books[i % len(books)]
        notional = round(rng.uniform(500_000, 25_000_000), 2)
        exec_id_v1 = f"{batch_run_id}-{trade_id}-V1"

        if i in stuck_indices:
            stuck_count += 1
            trades.append(
                TradeExecution(
                    execution_id=exec_id_v1,
                    batch_run_id=batch_run_id,
                    step_id=pricing_step_id,
                    trade_id=trade_id,
                    attempt_version=1,
                    rerun_of_execution_id=None,
                    rerun_trigger="INITIAL",
                    product=product,
                    book=book,
                    notional_usd=notional,
                    status="STUCK",
                    failure_reason="GRID_WORKER_LOCK_TIMEOUT",
                    error_detail="Worker node risk-grid-04 stopped heartbeating during VaR aggregation.",
                    pv_usd=None,
                    var_99_usd=None,
                    duration_ms=rng.randint(25000, 45000),
                    executed_at=executed_at,
                )
            )
            continue

        if i in failed_indices:
            reason_code, reason_msg = FAILURE_REASONS[i % len(FAILURE_REASONS)]
            trades.append(
                TradeExecution(
                    execution_id=exec_id_v1,
                    batch_run_id=batch_run_id,
                    step_id=pricing_step_id,
                    trade_id=trade_id,
                    attempt_version=1,
                    rerun_of_execution_id=None,
                    rerun_trigger="INITIAL",
                    product=product,
                    book=book,
                    notional_usd=notional,
                    status="FAILED",
                    failure_reason=reason_code,
                    error_detail=reason_msg,
                    pv_usd=None,
                    var_99_usd=None,
                    duration_ms=rng.randint(400, 1800),
                    executed_at=executed_at,
                )
            )
            if i in rerun_fixed_indices:
                # Trade-level re-run v2 succeeds after manual patch
                success_count += 1
                pv = round(notional * rng.uniform(-0.04, 0.06), 2)
                var99 = round(abs(notional) * rng.uniform(0.008, 0.025), 2)
                trades.append(
                    TradeExecution(
                        execution_id=f"{batch_run_id}-{trade_id}-V2",
                        batch_run_id=batch_run_id,
                        step_id=pricing_step_id,
                        trade_id=trade_id,
                        attempt_version=2,
                        rerun_of_execution_id=exec_id_v1,
                        rerun_trigger="MANUAL_PATCH",
                        product=product,
                        book=book,
                        notional_usd=notional,
                        status="SUCCESS",
                        failure_reason=None,
                        error_detail=None,
                        pv_usd=pv,
                        var_99_usd=var99,
                        duration_ms=rng.randint(120, 450),
                        executed_at=executed_at + timedelta(minutes=18),
                    )
                )
            else:
                failed_count += 1
            continue

        # Normal successful trade
        success_count += 1
        pv = round(notional * rng.uniform(-0.04, 0.06), 2)
        var99 = round(abs(notional) * rng.uniform(0.008, 0.025), 2)
        trades.append(
            TradeExecution(
                execution_id=exec_id_v1,
                batch_run_id=batch_run_id,
                step_id=pricing_step_id,
                trade_id=trade_id,
                attempt_version=1,
                rerun_of_execution_id=None,
                rerun_trigger="INITIAL",
                product=product,
                book=book,
                notional_usd=notional,
                status="SUCCESS",
                failure_reason=None,
                error_detail=None,
                pv_usd=pv,
                var_99_usd=var99,
                duration_ms=rng.randint(80, 420),
                executed_at=executed_at,
            )
        )

    return trades, success_count, failed_count, stuck_count


async def seed_database(database_url: str | None = None) -> dict[str, int]:
    """Create tables (if needed) and deterministically seed 30 business days of risk batch data."""
    if database_url:
        engine, session_factory = create_engine_and_session(database_url)
    else:
        engine, session_factory = create_engine_and_session()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    rng = random.Random(42)
    today = date(2026, 12, 10)
    biz_dates = _business_dates(today, 30)

    async with session_factory() as session:
        # Clear existing rows in FK order
        await session.execute(delete(TradeExecution))
        await session.execute(delete(BatchStep))
        await session.execute(delete(BatchRun))
        await session.execute(delete(BatchDefinition))

        for defn in BATCH_DEFINITIONS:
            session.add(BatchDefinition(**defn))

        total_runs = 0
        total_trade_rows = 0

        for day_idx, bdate in enumerate(biz_dates):
            is_today = bdate == today
            for defn in BATCH_DEFINITIONS:
                bname = defn["batch_name"]
                product = defn["product_line"]
                base_start = datetime.combine(bdate, time(18, 0)) + timedelta(minutes=15 * BATCH_DEFINITIONS.index(defn))

                # Default healthy durations
                step_durs = [
                    rng.randint(60, 110),   # MARKET_DATA_LOAD
                    rng.randint(80, 140),   # POSITION_SNAPSHOT
                    rng.randint(120, 210),  # CURVE_CALIBRATION
                    rng.randint(420, 620),  # PRICING_VALUATION
                    rng.randint(150, 260),  # VAR_AGGREGATION
                    rng.randint(30, 60),    # REPORT_PUBLISH
                ]
                total_trades = 40

                # --- Today's showcase scenarios ---
                if is_today and bname == "EOD_VAR_CALC":
                    # Partial success with 8 initial failures, 5 fixed in v2, 3 still failed
                    run_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                    total_trades = 80
                    failed_idx = {5, 14, 23, 31, 44, 52, 63, 71}
                    fixed_idx = {5, 14, 23, 31, 44}
                    steps = _build_steps(
                        run_id, base_start, step_durs, total_trades,
                        failed_step_idx=4, failed_status="COMPLETED",
                        failed_trades_count=3,
                        error_code="PARTIAL_PRICING_ERRORS",
                        error_message="8 trades failed initially; 5 recovered via v2 manual patch, 3 remain failed.",
                    )
                    trades, ok_c, fail_c, stuck_c = _build_trades(
                        rng, run_id, f"{run_id}-S4", product, total_trades,
                        failed_idx, fixed_idx, set(), base_start + timedelta(minutes=8)
                    )
                    dur = sum(step_durs)
                    session.add(BatchRun(
                        batch_run_id=run_id, batch_name=bname, business_date=bdate,
                        run_version=1, rerun_reason=None, status="PARTIAL_SUCCESS",
                        started_at=base_start, ended_at=base_start + timedelta(seconds=dur),
                        duration_sec=dur, total_trades=total_trades,
                        success_trades=ok_c, failed_trades=fail_c, stuck_trades=stuck_c,
                        failure_reason="3 trades still failing after v2 patch (MISSING_VOL_SURFACE / INVALID_COUNTERPARTY).",
                    ))
                    session.add_all(steps)
                    session.add_all(trades)
                    total_runs += 1
                    total_trade_rows += len(trades)
                    continue

                if is_today and bname == "EOD_GREEKS_RISK":
                    # DoD regression: PRICING_VALUATION spikes 3x slower today
                    run_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                    step_durs = [95, 120, 190, 1740, 230, 45]
                    steps = _build_steps(run_id, base_start, step_durs, total_trades)
                    trades, ok_c, fail_c, stuck_c = _build_trades(
                        rng, run_id, f"{run_id}-S4", product, total_trades,
                        set(), set(), set(), base_start + timedelta(minutes=10)
                    )
                    dur = sum(step_durs)
                    session.add(BatchRun(
                        batch_run_id=run_id, batch_name=bname, business_date=bdate,
                        run_version=1, rerun_reason=None, status="COMPLETED",
                        started_at=base_start, ended_at=base_start + timedelta(seconds=dur),
                        duration_sec=dur, total_trades=total_trades,
                        success_trades=ok_c, failed_trades=fail_c, stuck_trades=stuck_c,
                    ))
                    session.add_all(steps)
                    session.add_all(trades)
                    total_runs += 1
                    total_trade_rows += len(trades)
                    continue

                if is_today and bname == "INTRADAY_CREDIT_EXP":
                    # Full batch re-run: R1 failed at CURVE_CALIBRATION, R2 succeeded
                    run1_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                    steps1 = _build_steps(
                        run1_id, base_start, step_durs, total_trades,
                        failed_step_idx=3, failed_status="FAILED",
                        failed_trades_count=total_trades,
                        error_code="CURVE_CALIBRATION_DIVERGED",
                        error_message="CDS hazard rate bootstrap failed to converge for IG_CORP.",
                    )
                    dur1 = sum(step_durs[:3])
                    session.add(BatchRun(
                        batch_run_id=run1_id, batch_name=bname, business_date=bdate,
                        run_version=1, rerun_reason=None, status="FAILED",
                        started_at=base_start, ended_at=base_start + timedelta(seconds=dur1),
                        duration_sec=dur1, total_trades=total_trades,
                        success_trades=0, failed_trades=total_trades, stuck_trades=0,
                        failure_reason="CURVE_CALIBRATION_DIVERGED in step 3",
                    ))
                    session.add_all(steps1)
                    total_runs += 1

                    # R2 full batch re-run
                    run2_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R2"
                    r2_start = base_start + timedelta(minutes=35)
                    steps2 = _build_steps(run2_id, r2_start, step_durs, total_trades)
                    trades2, ok_c, fail_c, stuck_c = _build_trades(
                        rng, run2_id, f"{run2_id}-S4", product, total_trades,
                        set(), set(), set(), r2_start + timedelta(minutes=8)
                    )
                    dur2 = sum(step_durs)
                    session.add(BatchRun(
                        batch_run_id=run2_id, batch_name=bname, business_date=bdate,
                        run_version=2, rerun_reason="Re-run after CDS curve vendor feed hotfix",
                        status="COMPLETED",
                        started_at=r2_start, ended_at=r2_start + timedelta(seconds=dur2),
                        duration_sec=dur2, total_trades=total_trades,
                        success_trades=ok_c, failed_trades=fail_c, stuck_trades=stuck_c,
                    ))
                    session.add_all(steps2)
                    session.add_all(trades2)
                    total_runs += 1
                    total_trade_rows += len(trades2)
                    continue

                if is_today and bname == "STRESS_TEST_CCAR":
                    # Stuck batch at step 5 VAR_AGGREGATION
                    run_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                    step_durs_stuck = [90, 115, 180, 520, 2700, 0]
                    steps = _build_steps(
                        run_id, base_start, step_durs_stuck, total_trades,
                        failed_step_idx=5, failed_status="STUCK",
                        failed_trades_count=4,
                        error_code="GRID_WORKER_LOCK_TIMEOUT",
                        error_message="Step stalled 45m waiting on distributed lock risk-grid-04.",
                    )
                    trades, ok_c, fail_c, stuck_c = _build_trades(
                        rng, run_id, f"{run_id}-S5", product, total_trades,
                        set(), set(), {12, 19, 27, 34}, base_start + timedelta(minutes=15)
                    )
                    dur = sum(step_durs_stuck)
                    session.add(BatchRun(
                        batch_run_id=run_id, batch_name=bname, business_date=bdate,
                        run_version=1, rerun_reason=None, status="STUCK",
                        started_at=base_start, ended_at=None,
                        duration_sec=dur, total_trades=total_trades,
                        success_trades=ok_c, failed_trades=0, stuck_trades=stuck_c,
                        failure_reason="Stuck in VAR_AGGREGATION: GRID_WORKER_LOCK_TIMEOUT",
                    ))
                    session.add_all(steps)
                    session.add_all(trades)
                    total_runs += 1
                    total_trade_rows += len(trades)
                    continue

                # --- Historical days (30-day history with rich multi-version & re-run scenarios) ---
                # 1. 2026-12-08 EOD_VAR_CALC: trade v1 -> v2 -> v3 progression
                if bdate == date(2026, 12, 8) and bname == "EOD_VAR_CALC":
                    run_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                    total_trades = 60
                    failed_idx = {10, 22, 35}
                    fixed_idx = {22, 35}
                    steps = _build_steps(
                        run_id, base_start, step_durs, total_trades,
                        failed_step_idx=4, failed_status="COMPLETED",
                        failed_trades_count=0,
                    )
                    trades, ok_c, fail_c, stuck_c = _build_trades(
                        rng, run_id, f"{run_id}-S4", product, total_trades,
                        failed_idx, fixed_idx, set(), base_start + timedelta(minutes=8)
                    )
                    # Add v2 (AUTO_RETRY, still FAILED) and v3 (MANUAL_PATCH, SUCCESS) for TRD-IR0010
                    v1_exec = next(t for t in trades if t.trade_id == "TRD-IR0010")
                    v2_exec = TradeExecution(
                        execution_id=f"{run_id}-TRD-IR0010-V2",
                        batch_run_id=run_id,
                        step_id=v1_exec.step_id,
                        trade_id="TRD-IR0010",
                        attempt_version=2,
                        rerun_of_execution_id=v1_exec.execution_id,
                        rerun_trigger="AUTO_RETRY",
                        product=product,
                        book=v1_exec.book,
                        notional_usd=v1_exec.notional_usd,
                        status="FAILED",
                        failure_reason="STALE_FX_RATE",
                        error_detail="Auto-retry still saw stale WM/Reuters 4PM fixing.",
                        pv_usd=None,
                        var_99_usd=None,
                        duration_ms=420,
                        executed_at=base_start + timedelta(minutes=14),
                    )
                    v3_exec = TradeExecution(
                        execution_id=f"{run_id}-TRD-IR0010-V3",
                        batch_run_id=run_id,
                        step_id=v1_exec.step_id,
                        trade_id="TRD-IR0010",
                        attempt_version=3,
                        rerun_of_execution_id=v2_exec.execution_id,
                        rerun_trigger="MANUAL_PATCH",
                        product=product,
                        book=v1_exec.book,
                        notional_usd=v1_exec.notional_usd,
                        status="SUCCESS",
                        failure_reason=None,
                        error_detail=None,
                        pv_usd=round(v1_exec.notional_usd * 0.021, 2),
                        var_99_usd=round(v1_exec.notional_usd * 0.013, 2),
                        duration_ms=190,
                        executed_at=base_start + timedelta(minutes=26),
                    )
                    trades.extend([v2_exec, v3_exec])
                    ok_c += 1
                    fail_c -= 1
                    dur = sum(step_durs)
                    session.add(BatchRun(
                        batch_run_id=run_id, batch_name=bname, business_date=bdate,
                        run_version=1, rerun_reason=None, status="COMPLETED",
                        started_at=base_start, ended_at=base_start + timedelta(seconds=dur),
                        duration_sec=dur, total_trades=total_trades,
                        success_trades=ok_c, failed_trades=fail_c, stuck_trades=stuck_c,
                    ))
                    session.add_all(steps)
                    session.add_all(trades)
                    total_runs += 1
                    total_trade_rows += len(trades)
                    continue

                # 2. 2026-12-04 STRESS_TEST_CCAR: 3-version batch re-run (R1 FAILED -> R2 PARTIAL -> R3 COMPLETED)
                if bdate == date(2026, 12, 4) and bname == "STRESS_TEST_CCAR":
                    r1_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                    steps1 = _build_steps(
                        r1_id, base_start, step_durs, total_trades,
                        failed_step_idx=1, failed_status="FAILED",
                        failed_trades_count=total_trades,
                        error_code="MARKET_DATA_FEED_DOWN",
                        error_message="Bloomberg EOD FX forward curve feed timed out.",
                    )
                    session.add(BatchRun(
                        batch_run_id=r1_id, batch_name=bname, business_date=bdate,
                        run_version=1, rerun_reason=None, status="FAILED",
                        started_at=base_start, ended_at=base_start + timedelta(seconds=step_durs[0]),
                        duration_sec=step_durs[0], total_trades=total_trades,
                        success_trades=0, failed_trades=total_trades, stuck_trades=0,
                        failure_reason="MARKET_DATA_FEED_DOWN in step 1",
                    ))
                    session.add_all(steps1)
                    total_runs += 1

                    r2_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R2"
                    r2_start = base_start + timedelta(minutes=25)
                    steps2 = _build_steps(
                        r2_id, r2_start, step_durs, total_trades,
                        failed_step_idx=4, failed_status="COMPLETED",
                        failed_trades_count=2, error_code="PARTIAL_PRICING_ERRORS",
                        error_message="2 FX NDF trades failed due to STALE_FX_RATE.",
                    )
                    t2, ok2, fail2, stuck2 = _build_trades(
                        rng, r2_id, f"{r2_id}-S4", product, total_trades,
                        {4, 15}, set(), set(), r2_start + timedelta(minutes=8)
                    )
                    session.add(BatchRun(
                        batch_run_id=r2_id, batch_name=bname, business_date=bdate,
                        run_version=2, rerun_reason="Re-run after FX feed restored", status="PARTIAL_SUCCESS",
                        started_at=r2_start, ended_at=r2_start + timedelta(seconds=sum(step_durs)),
                        duration_sec=sum(step_durs), total_trades=total_trades,
                        success_trades=ok2, failed_trades=fail2, stuck_trades=stuck2,
                        failure_reason="2 trades failed with STALE_FX_RATE",
                    ))
                    session.add_all(steps2)
                    session.add_all(t2)
                    total_runs += 1
                    total_trade_rows += len(t2)

                    r3_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R3"
                    r3_start = base_start + timedelta(minutes=55)
                    steps3 = _build_steps(r3_id, r3_start, step_durs, total_trades)
                    t3, ok3, fail3, stuck3 = _build_trades(
                        rng, r3_id, f"{r3_id}-S4", product, total_trades,
                        set(), set(), set(), r3_start + timedelta(minutes=8)
                    )
                    session.add(BatchRun(
                        batch_run_id=r3_id, batch_name=bname, business_date=bdate,
                        run_version=3, rerun_reason="Full clean re-run after NDF fixing patch", status="COMPLETED",
                        started_at=r3_start, ended_at=r3_start + timedelta(seconds=sum(step_durs)),
                        duration_sec=sum(step_durs), total_trades=total_trades,
                        success_trades=ok3, failed_trades=fail3, stuck_trades=stuck3,
                    ))
                    session.add_all(steps3)
                    session.add_all(t3)
                    total_runs += 1
                    total_trade_rows += len(t3)
                    continue

                run_id = f"RUN-{bdate.strftime('%Y%m%d')}-{bname}-R1"
                # Add a realistic partial-success day earlier in the month
                if day_idx in (12, 22) and bname == "EOD_VAR_CALC":
                    failed_idx = {7, 18, 29}
                    fixed_idx = {7, 18}
                    status = "PARTIAL_SUCCESS"
                    fail_reason = "1 trade failed with PRICING_TIMEOUT"
                else:
                    failed_idx = set()
                    fixed_idx = set()
                    status = "COMPLETED"
                    fail_reason = None

                steps = _build_steps(run_id, base_start, step_durs, total_trades)
                trades, ok_c, fail_c, stuck_c = _build_trades(
                    rng, run_id, f"{run_id}-S4", product, total_trades,
                    failed_idx, fixed_idx, set(), base_start + timedelta(minutes=8)
                )
                dur = sum(step_durs)
                session.add(BatchRun(
                    batch_run_id=run_id, batch_name=bname, business_date=bdate,
                    run_version=1, rerun_reason=None, status=status,
                    started_at=base_start, ended_at=base_start + timedelta(seconds=dur),
                    duration_sec=dur, total_trades=total_trades,
                    success_trades=ok_c, failed_trades=fail_c, stuck_trades=stuck_c,
                    failure_reason=fail_reason,
                ))
                session.add_all(steps)
                session.add_all(trades)
                total_runs += 1
                total_trade_rows += len(trades)

        await session.commit()

    await engine.dispose()
    return {"batch_runs": total_runs, "trade_executions": total_trade_rows}


if __name__ == "__main__":
    from mcp_server.infra_ops_server import reset_infra_ops_state

    counts = asyncio.run(seed_database())
    reset_infra_ops_state()
    print(f"Seeded database and reset infra-ops state successfully: {counts}")
