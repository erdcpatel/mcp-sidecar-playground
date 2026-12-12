import json
from pathlib import Path

import pytest
from fastmcp import Client

from agent_orchestrator.langgraph_agent import build_mcp_client_config, select_skill_name
from mcp_server.infra_ops_server import mcp as infra_mcp, reset_infra_ops_state
from mcp_server.market_data_server import mcp as market_mcp


@pytest.mark.anyio
async def test_infra_ops_mcp_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    state_file = tmp_path / "infra_ops_state.json"
    monkeypatch.setenv("INFRA_OPS_STATE_PATH", str(state_file))

    async with Client(infra_mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        assert {"check_grid_lock", "release_grid_lock", "create_incident_ticket"}.issubset(tools)

        lock = json.loads((await client.call_tool("check_grid_lock", {"lock_id": "risk-grid-04"})).content[0].text)
        assert lock["is_orphaned"] is True
        assert lock["status"] == "LOCKED"

        released = json.loads(
            (
                await client.call_tool(
                    "release_grid_lock",
                    {"lock_id": "risk-grid-04", "reason": "Test cleanup"},
                )
            ).content[0].text
        )
        assert released["released"] is True

        ticket = json.loads(
            (
                await client.call_tool(
                    "create_incident_ticket",
                    {"title": "Orphaned lock on risk-grid-04", "severity": "SEV2", "summary": "Test"},
                )
            ).content[0].text
        )
        assert ticket["ticket_id"] == "INC-4091"

    # Separate session should observe persisted lock release & ticket counter
    async with Client(infra_mcp) as client2:
        lock_after = json.loads(
            (await client2.call_tool("check_grid_lock", {"lock_id": "risk-grid-04"})).content[0].text
        )
        assert lock_after["status"] == "FREE"
        assert lock_after["is_orphaned"] is False

        ticket2 = json.loads(
            (
                await client2.call_tool(
                    "create_incident_ticket",
                    {"title": "Follow-up ticket", "severity": "SEV3", "summary": "Persisted counter"},
                )
            ).content[0].text
        )
        assert ticket2["ticket_id"] == "INC-4092"

    # Reset restores default seeded demo state
    reset_infra_ops_state(state_file)
    async with Client(infra_mcp) as client3:
        lock_reset = json.loads(
            (await client3.call_tool("check_grid_lock", {"lock_id": "risk-grid-04"})).content[0].text
        )
        assert lock_reset["status"] == "LOCKED"
        assert lock_reset["is_orphaned"] is True


def test_infra_ops_concurrent_mutations_preserve_all_updates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from concurrent.futures import ThreadPoolExecutor

    from mcp_server.infra_ops_server import create_incident_ticket, release_grid_lock

    state_file = tmp_path / "concurrent_state.json"
    monkeypatch.setenv("INFRA_OPS_STATE_PATH", str(state_file))

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [
            pool.submit(release_grid_lock, "risk-grid-04", "Concurrent test"),
            *[pool.submit(create_incident_ticket, f"Ticket {i}", "SEV2", "") for i in range(5)],
        ]
        results = [f.result() for f in futures]

    ticket_ids = [r["ticket_id"] for r in results[1:]]
    assert len(set(ticket_ids)) == 5
    saved = json.loads(state_file.read_text(encoding="utf-8"))
    assert saved["locks"]["risk-grid-04"]["status"] == "FREE"
    assert len(saved["tickets"]) == 5


@pytest.mark.anyio
async def test_market_data_mcp_tools():
    async with Client(market_mcp) as client:
        tools = {t.name for t in await client.list_tools()}
        assert {"check_market_data_feed", "list_all_feed_statuses"}.issubset(tools)

        feeds = json.loads((await client.call_tool("list_all_feed_statuses", {})).content[0].text)
        by_err = {f["related_error_code"]: f for f in feeds}
        assert by_err["MISSING_VOL_SURFACE"]["auto_recoverable"] is True
        assert by_err["INVALID_COUNTERPARTY"]["auto_recoverable"] is False


def test_multi_server_config_and_skill_routing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("INFRA_OPS_STATE_PATH", "custom_infra_state.json")
    cfg = build_mcp_client_config("stdio")
    assert set(cfg.keys()) == {"risk-batch-mcp", "infra-ops-mcp", "market-data-mcp"}
    assert cfg["infra-ops-mcp"]["env"]["INFRA_OPS_STATE_PATH"] == str(
        (tmp_path / "custom_infra_state.json").resolve()
    )
    assert (
        select_skill_name("Diagnose stuck CCAR, check upstream grid locks and market data feeds, and remediate")
        == "cross-system-remediation"
    )
