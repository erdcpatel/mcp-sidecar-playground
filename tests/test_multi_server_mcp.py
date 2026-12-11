import json

import pytest
from fastmcp import Client

from agent_orchestrator.langgraph_agent import build_mcp_client_config, select_skill_name
from mcp_server.infra_ops_server import mcp as infra_mcp
from mcp_server.market_data_server import mcp as market_mcp


@pytest.mark.anyio
async def test_infra_ops_mcp_tools():
    async with Client(infra_mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        assert {"check_grid_lock", "release_grid_lock", "create_incident_ticket"}.issubset(tools)

        lock = json.loads((await client.call_tool("check_grid_lock", {"lock_id": "risk-grid-04"})).content[0].text)
        assert lock["is_orphaned"] is True

        ticket = json.loads(
            (
                await client.call_tool(
                    "create_incident_ticket",
                    {"title": "Orphaned lock on risk-grid-04", "severity": "SEV2", "summary": "Test"},
                )
            ).content[0]
            .text
        )
        assert ticket["ticket_id"].startswith("INC-")


@pytest.mark.anyio
async def test_market_data_mcp_tools():
    async with Client(market_mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        assert {"check_market_data_feed", "list_all_feed_statuses"}.issubset(tools)

        feeds = json.loads((await client.call_tool("list_all_feed_statuses", {})).content[0].text)
        by_err = {f["related_error_code"]: f for f in feeds}
        assert by_err["MISSING_VOL_SURFACE"]["auto_recoverable"] is True
        assert by_err["INVALID_COUNTERPARTY"]["auto_recoverable"] is False


def test_multi_server_config_and_skill_routing():
    cfg = build_mcp_client_config("stdio")
    assert set(cfg.keys()) == {"risk-batch-mcp", "infra-ops-mcp", "market-data-mcp"}
    assert (
        select_skill_name("Diagnose stuck CCAR, check upstream grid locks and market data feeds, and remediate")
        == "cross-system-remediation"
    )
