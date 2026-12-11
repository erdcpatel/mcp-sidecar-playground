import argparse
from datetime import datetime, timezone
from typing import Any

from fastmcp import FastMCP

mcp = FastMCP(
    name="infra-ops-mcp",
    instructions=(
        "Infrastructure & Incident Ops MCP server. Use to inspect/release distributed grid worker locks "
        "and create audit incident tickets."
    ),
)

# Stateful in-memory mock store for demoing cross-system lock diagnostics & release
_GRID_LOCKS: dict[str, dict[str, Any]] = {
    "risk-grid-04": {
        "lock_id": "risk-grid-04",
        "status": "LOCKED",
        "holder_job": "RUN-20261210-STRESS_TEST_CCAR-R1",
        "locked_since": "2026-12-10T18:35:00Z",
        "heartbeat_age_sec": 2700,
        "is_orphaned": True,
        "worker_node": "grid-worker-04.internal",
    },
    "risk-grid-01": {
        "lock_id": "risk-grid-01",
        "status": "FREE",
        "holder_job": None,
        "locked_since": None,
        "heartbeat_age_sec": 0,
        "is_orphaned": False,
        "worker_node": "grid-worker-01.internal",
    },
}

_TICKETS: list[dict[str, Any]] = []


@mcp.tool()
def check_grid_lock(lock_id: str = "risk-grid-04") -> dict[str, Any]:
    """Check whether a distributed risk-grid worker lock is FREE, LOCKED, or orphaned."""
    lock = _GRID_LOCKS.get(lock_id)
    if not lock:
        return {"lock_id": lock_id, "status": "UNKNOWN", "message": f"No lock found for {lock_id}"}
    return lock


@mcp.tool()
def release_grid_lock(lock_id: str = "risk-grid-04", reason: str = "Orphaned lock cleanup") -> dict[str, Any]:
    """Release a stuck/orphaned distributed grid worker lock so blocked aggregation jobs can resume."""
    lock = _GRID_LOCKS.get(lock_id)
    if not lock:
        return {"lock_id": lock_id, "released": False, "message": f"No lock found for {lock_id}"}
    prev_holder = lock["holder_job"]
    lock["status"] = "FREE"
    lock["holder_job"] = None
    lock["heartbeat_age_sec"] = 0
    lock["is_orphaned"] = False
    return {
        "lock_id": lock_id,
        "released": True,
        "previous_holder": prev_holder,
        "reason": reason,
        "released_at": datetime.now(timezone.utc).isoformat(),
    }


@mcp.tool()
def create_incident_ticket(title: str, severity: str = "SEV2", summary: str = "") -> dict[str, Any]:
    """Create an audit incident ticket (mock Jira/ServiceNow) documenting root cause and remediation."""
    ticket_id = f"INC-{4090 + len(_TICKETS) + 1}"
    ticket = {
        "ticket_id": ticket_id,
        "title": title,
        "severity": severity,
        "summary": summary,
        "status": "OPEN",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    _TICKETS.append(ticket)
    return ticket


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Infra Ops FastMCP server.")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args()
    if args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
