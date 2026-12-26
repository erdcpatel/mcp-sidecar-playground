import argparse
import copy
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

from fastmcp import FastMCP

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_STATE_PATH = REPO_ROOT / "data" / "infra_ops_state.json"

mcp = FastMCP(
    name="infra-ops-mcp",
    instructions=(
        "Infrastructure & Incident Ops MCP server. Use to inspect/release distributed grid worker locks "
        "and create audit incident tickets."
    ),
)

_DEFAULT_GRID_LOCKS: dict[str, dict[str, Any]] = {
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


def get_state_path() -> Path:
    env_path = os.getenv("INFRA_OPS_STATE_PATH")
    return Path(env_path) if env_path else DEFAULT_STATE_PATH


def _default_state() -> dict[str, Any]:
    return {"locks": copy.deepcopy(_DEFAULT_GRID_LOCKS), "tickets": []}


def _load_state(path: Optional[Path] = None) -> dict[str, Any]:
    target = path or get_state_path()
    if not target.exists():
        return _default_state()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("locks"), dict) and isinstance(data.get("tickets"), list):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return _default_state()


def _save_state(state: dict[str, Any], path: Optional[Path] = None) -> None:
    target = path or get_state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_suffix(f"{target.suffix}.tmp.{os.getpid()}")
    tmp_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp_path, target)


@contextmanager
def _state_lock(path: Optional[Path] = None) -> Iterator[None]:
    """Serialize read-modify-write mutations across concurrent stdio subprocesses."""
    target = path or get_state_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_suffix(f"{target.suffix}.lock")
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        if fcntl is not None:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def reset_infra_ops_state(path: Optional[Path] = None) -> dict[str, Any]:
    """Reset persisted grid locks and incident tickets back to default seeded demo state."""
    with _state_lock(path):
        state = _default_state()
        _save_state(state, path)
        return state


@mcp.tool()
def check_grid_lock(lock_id: str = "risk-grid-04") -> dict[str, Any]:
    """Check whether a distributed risk-grid worker lock is FREE, LOCKED, or orphaned."""
    state = _load_state()
    lock = state["locks"].get(lock_id)
    if not lock:
        return {"lock_id": lock_id, "status": "UNKNOWN", "message": f"No lock found for {lock_id}"}
    return lock


@mcp.tool()
def release_grid_lock(lock_id: str = "risk-grid-04", reason: str = "Orphaned lock cleanup") -> dict[str, Any]:
    """Release a stuck/orphaned distributed grid worker lock so blocked aggregation jobs can resume."""
    with _state_lock():
        state = _load_state()
        lock = state["locks"].get(lock_id)
        if not lock:
            return {"lock_id": lock_id, "released": False, "message": f"No lock found for {lock_id}"}
        prev_holder = lock["holder_job"]
        lock["status"] = "FREE"
        lock["holder_job"] = None
        lock["heartbeat_age_sec"] = 0
        lock["is_orphaned"] = False
        _save_state(state)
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
    with _state_lock():
        state = _load_state()
        tickets: list[dict[str, Any]] = state["tickets"]
        ticket_id = f"INC-{4090 + len(tickets) + 1}"
        ticket = {
            "ticket_id": ticket_id,
            "title": title,
            "severity": severity,
            "summary": summary,
            "status": "OPEN",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        tickets.append(ticket)
        _save_state(state)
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
