import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.database import create_engine_and_session, get_db
from backend.app.main import app
from backend.scripts.seed_db import seed_database


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_risk.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    asyncio.run(seed_database(db_url))

    _, session_factory = create_engine_and_session(db_url)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_and_definitions(client: TestClient):
    assert client.get("/health").json() == {"status": "ok"}
    defs = client.get("/api/v1/definitions").json()
    assert len(defs) == 4
    assert {d["batch_name"] for d in defs} == {
        "EOD_VAR_CALC",
        "EOD_GREEKS_RISK",
        "INTRADAY_CREDIT_EXP",
        "STRESS_TEST_CCAR",
    }


def test_daily_summary_latest_date(client: TestClient):
    res = client.get("/api/v1/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["business_date"] == "2026-12-10"
    assert data["total_runs"] == 5  # 4 batches + 1 full batch re-run (INTRADAY_CREDIT_EXP R2)
    assert data["completed_runs"] == 2
    assert data["partial_success_runs"] == 1
    assert data["failed_runs"] == 1
    assert data["stuck_runs"] == 1


def test_dod_comparison_shows_greeks_regression(client: TestClient):
    res = client.get("/api/v1/batches/compare-dod", params={"batch_name": "EOD_GREEKS_RISK"})
    assert res.status_code == 200
    data = res.json()
    assert data["current_date"] == "2026-12-10"
    assert data["previous_date"] == "2026-12-09"
    assert data["duration_delta_sec"] > 0
    pricing_step = next(s for s in data["step_deltas"] if s["step_name"] == "PRICING_VALUATION")
    assert pricing_step["current_duration_sec"] == 1740
    assert pricing_step["delta_sec"] > 1000


def test_trade_drilldown_and_versioned_rerun(client: TestClient):
    run_id = "RUN-20261210-EOD_VAR_CALC-R1"
    failed = client.get(f"/api/v1/batches/{run_id}/trades", params={"status": "FAILED"}).json()
    assert len(failed) == 3

    # Check a trade that already has v1 FAILED and v2 SUCCESS
    history = client.get("/api/v1/trades/TRD-IR0005/history", params={"batch_run_id": run_id}).json()
    assert [h["attempt_version"] for h in history] == [1, 2]
    assert [h["status"] for h in history] == ["FAILED", "SUCCESS"]

    # Re-run the remaining 3 failed trades
    rerun_res = client.post(
        "/api/v1/trades/rerun",
        json={"batch_run_id": run_id, "rerun_trigger": "MANUAL_PATCH", "fix_failures": True},
    )
    assert rerun_res.status_code == 200
    payload = rerun_res.json()
    assert payload["rerun_count"] == 3
    assert payload["updated_batch_status"] == "COMPLETED"
    assert payload["failed_trades"] == 0
    assert payload["success_trades"] == 80
