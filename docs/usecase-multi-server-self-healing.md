# Use Case: Multi-Server MCP Cross-System Self-Healing

This use case demonstrates **Multi-Server MCP Composition**—one LangGraph Agent Orchestrator coordinating **3 independent MCP servers** (`risk-batch-mcp`, `infra-ops-mcp`, and `market-data-mcp`) to diagnose, gate, and safely remediate failures across systems.

---

## 1. Why 3 Separate MCP Servers?

In real enterprise environments, one team owns **Risk Batch Runs**, another owns **Grid Infrastructure & Ticketing**, and another owns **Market Data Feeds**. With MCP, you don't merge them into one monolithic API—each domain exposes its own focused FastMCP server, and `MultiServerMCPClient` in `agent_orchestrator/langgraph_agent.py` composes all 3 into one unified toolset for `qwen3:8b`.

---

## 2. End-to-End Flow

> **Prompt**: *"Diagnose today's stuck `STRESS_TEST_CCAR` and failed `EOD_VAR_CALC`, check upstream grid locks and market data feeds, and remediate what is safe."*

```mermaid
sequenceDiagram
    autonumber
    actor Analyst
    participant UI as React UI
    participant Agent as LangGraph Orchestrator
    participant Risk as risk-batch-mcp (9 tools)
    participant Infra as infra-ops-mcp (3 tools)
    participant Mkt as market-data-mcp (2 tools)

    Analyst->>UI: Send cross-system remediation prompt
    UI->>Agent: POST /api/v1/chat/stream (mode="langgraph")
    Agent->>Agent: prepare_context -> loads cross-system-remediation.md
    Agent->>Risk: diagnose_stuck_or_failed_batches() + list_batch_trades(FAILED)
    Risk-->>Agent: CCAR STUCK (risk-grid-04), EOD_VAR_CALC 3 failed trades
    Agent->>Infra: check_grid_lock("risk-grid-04")
    Infra-->>Agent: LOCKED (is_orphaned=true)
    Agent->>Mkt: list_all_feed_statuses()
    Mkt-->>Agent: EQ_VOL_SURFACE=PATCHED (safe), COUNTERPARTY_LEI=MISSING (unsafe)
    Agent->>UI: approval_required (LangGraph interrupt before release_grid_lock / rerun_failed_trades)
    Analyst->>UI: Click "Approve & Execute"
    UI->>Agent: POST /api/v1/chat/approve
    Agent->>Infra: release_grid_lock("risk-grid-04") + create_incident_ticket()
    Agent->>Risk: rerun_failed_trades(only auto-recoverable trades)
    Agent-->>UI: Final remediation summary + ticket ID
```

---

## 3. Files & Their Roles in This Use Case

| File | Role & Importance |
| :--- | :--- |
| `mcp_server/server.py` (`risk-batch-mcp`) | Owns risk batch status, sub-steps, and trade-level `v1 -> v2` re-runs (`diagnose_stuck_or_failed_batches`, `list_batch_trades`, `rerun_failed_trades`). |
| `mcp_server/infra_ops_server.py` (`infra-ops-mcp`) | Separate MCP server owning distributed worker locks (`check_grid_lock`, `release_grid_lock`) and audit incident tickets (`create_incident_ticket`). |
| `mcp_server/market_data_server.py` (`market-data-mcp`) | Separate MCP server owning upstream feed health (`list_all_feed_statuses`, `check_market_data_feed`) so the agent knows `MISSING_VOL_SURFACE` is safe to retry while `INVALID_COUNTERPARTY` is not. |
| `agent_orchestrator/skills/cross-system-remediation.md` | SOP playbook telling the agent the exact order: Diagnose → Check Infra/Feeds → Propose & Approve → Remediate only `auto_recoverable: true` items → Ticket & Verify. |
| `agent_orchestrator/langgraph_agent.py` | Connects all 3 servers via `MultiServerMCPClient`, loads the Skill, and protects `release_grid_lock` and `rerun_failed_trades` behind the LangGraph `interrupt()` Approval Gate. |
| `frontend/src/App.tsx` | Displays all 3 server badges & 14 tools in **MCP Capabilities**, streams the multi-server **Live Trace**, and renders the **Approve & Execute / Reject** card. |
