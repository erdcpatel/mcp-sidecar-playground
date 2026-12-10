import asyncio
import json
from pathlib import Path

import httpx
import pytest
from fastmcp import Client

from backend.app.database import create_engine_and_session, get_db
from backend.app.main import app
from backend.scripts.seed_db import seed_database
from mcp_server.server import mcp, set_client_factory


@pytest.fixture()
def mcp_env(tmp_path: Path):
    db_path = tmp_path / "test_mcp.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    asyncio.run(seed_database(db_url))

    _, session_factory = create_engine_and_session(db_url)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    set_client_factory(lambda: httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))
    yield
    app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_mcp_lists_tools_resources_and_prompts(mcp_env):
    async with Client(mcp) as client:
        tools = await client.list_tools()
        tool_names = {t.name for t in tools}
        assert {
            "get_daily_summary",
            "list_batch_runs",
            "get_batch_detail",
            "list_batch_trades",
            "get_trade_history",
            "compare_batch_dod",
            "diagnose_stuck_or_failed_batches",
            "get_batch_workflow_diagram",
            "rerun_failed_trades",
        }.issubset(tool_names)

        resources = await client.list_resources()
        resource_uris = {str(r.uri) for r in resources}
        assert "risk://glossary" in resource_uris
        assert "risk://failure-codes" in resource_uris

        templates = await client.list_resource_templates()
        assert any("risk://batches/{batch_run_id}/report" in str(t.uriTemplate) for t in templates)

        prompts = await client.list_prompts()
        prompt_names = {p.name for p in prompts}
        assert {"investigate_batch_failure", "dod_regression_review"}.issubset(prompt_names)


@pytest.mark.anyio
async def test_mcp_tools_and_resources_execution(mcp_env):
    async with Client(mcp) as client:
        # 1. Analytical DoD tool
        dod_res = await client.call_tool("compare_batch_dod", {"batch_name": "EOD_GREEKS_RISK"})
        dod_data = json.loads(dod_res.content[0].text)
        assert dod_data["top_bottleneck_step"]["step_name"] == "PRICING_VALUATION"
        assert dod_data["duration_delta_sec"] > 1000

        # 2. Cross-batch diagnostic tool
        diag_res = await client.call_tool("diagnose_stuck_or_failed_batches", {})
        diag_data = json.loads(diag_res.content[0].text)
        assert diag_data["problem_count"] == 3  # PARTIAL_SUCCESS + FAILED (R1) + STUCK

        # 3. Dynamic resource template
        report = await client.read_resource("risk://batches/RUN-20261210-STRESS_TEST_CCAR-R1/report")
        assert "GRID_WORKER_LOCK_TIMEOUT" in report[0].text

        # 4. Mutating tool with progress notifications
        rerun_res = await client.call_tool(
            "rerun_failed_trades",
            {"batch_run_id": "RUN-20261210-EOD_VAR_CALC-R1", "fix_failures": True},
        )
        rerun_data = json.loads(rerun_res.content[0].text)
        assert rerun_data["rerun_count"] == 3
        assert rerun_data["updated_batch_status"] == "COMPLETED"

        # 6. Workflow diagram tool
        wf_res = await client.call_tool(
            "get_batch_workflow_diagram",
            {"batch_run_id": "RUN-20261210-STRESS_TEST_CCAR-R1"},
        )
        wf_data = json.loads(wf_res.content[0].text)
        assert "```mermaid" in wf_data["mermaid"]
        assert "GRID_WORKER_LOCK_TIMEOUT" in wf_data["mermaid"]

        # 5. Prompt rendering
        prompt_res = await client.get_prompt("investigate_batch_failure", {"batch_run_id": "RUN-20261210-STRESS_TEST_CCAR-R1"})
        assert "RUN-20261210-STRESS_TEST_CCAR-R1" in prompt_res.messages[0].content.text
