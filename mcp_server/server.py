import argparse
import os
from typing import Any, Callable, Optional

import httpx
from fastmcp import Context, FastMCP

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

# Allow tests to override the HTTP client factory (e.g. with ASGITransport)
_client_factory: Callable[[], httpx.AsyncClient] = lambda: httpx.AsyncClient(
    base_url=API_BASE_URL, timeout=15.0
)


def set_client_factory(factory: Callable[[], httpx.AsyncClient]) -> None:
    """Override the httpx.AsyncClient factory (primarily for in-process testing)."""
    global _client_factory
    _client_factory = factory


async def _api_get(path: str, params: Optional[dict[str, Any]] = None) -> Any:
    clean_params = {k: v for k, v in (params or {}).items() if v is not None}
    async with _client_factory() as client:
        resp = await client.get(path, params=clean_params)
        resp.raise_for_status()
        return resp.json()


async def _api_post(path: str, json_body: dict[str, Any]) -> Any:
    async with _client_factory() as client:
        resp = await client.post(path, json=json_body)
        resp.raise_for_status()
        return resp.json()


mcp = FastMCP(
    name="risk-batch-mcp",
    instructions=(
        "MCP sidecar for Daily Batch Finance Risk Calculations. "
        "Use tools to inspect batch runs, sub-steps, Day-over-Day comparisons, and trade versions. "
        "Consult risk://glossary and risk://failure-codes resources when explaining domain terms or errors."
    ),
)


# ---------------------------------------------------------------------------
# Tools (API-backed)
# ---------------------------------------------------------------------------


@mcp.tool()
async def get_daily_summary(business_date: Optional[str] = None) -> dict[str, Any]:
    """Get an aggregate summary across all risk batches for a business_date (YYYY-MM-DD, defaults to latest)."""
    return await _api_get("/api/v1/summary", {"business_date": business_date})


@mcp.tool()
async def list_batch_runs(
    business_date: Optional[str] = None,
    batch_name: Optional[str] = None,
    status: Optional[str] = None,
    product_line: Optional[str] = None,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """List daily batch runs filtered by business_date, batch_name, status (COMPLETED/PARTIAL_SUCCESS/FAILED/STUCK), or product_line."""
    return await _api_get(
        "/api/v1/batches",
        {
            "business_date": business_date,
            "batch_name": batch_name,
            "status": status,
            "product_line": product_line,
            "limit": limit,
        },
    )


@mcp.tool()
async def get_batch_detail(batch_run_id: str) -> dict[str, Any]:
    """Get full details for a specific batch_run_id including its definition and ordered sub-steps."""
    return await _api_get(f"/api/v1/batches/{batch_run_id}")


@mcp.tool()
async def list_batch_trades(
    batch_run_id: str,
    status: Optional[str] = None,
    latest_only: bool = True,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """List trade executions inside a batch_run_id, optionally filtered by status (SUCCESS, FAILED, STUCK)."""
    return await _api_get(
        f"/api/v1/batches/{batch_run_id}/trades",
        {"status": status, "latest_only": latest_only, "limit": limit},
    )


@mcp.tool()
async def get_trade_history(trade_id: str, batch_run_id: Optional[str] = None) -> list[dict[str, Any]]:
    """Get all execution attempts (v1, v2, ...) for a trade_id to inspect re-runs and fixes."""
    return await _api_get(f"/api/v1/trades/{trade_id}/history", {"batch_run_id": batch_run_id})


# ---------------------------------------------------------------------------
# Tools (MCP-native analytical & operational tools)
# ---------------------------------------------------------------------------


@mcp.tool()
async def compare_batch_dod(
    batch_name: str,
    current_date: Optional[str] = None,
    previous_date: Optional[str] = None,
) -> dict[str, Any]:
    """Compare a batch_name Day-over-Day and highlight the sub-step causing the largest duration change."""
    data = await _api_get(
        "/api/v1/batches/compare-dod",
        {
            "batch_name": batch_name,
            "current_date": current_date,
            "previous_date": previous_date,
        },
    )
    step_deltas = data.get("step_deltas", [])
    top_bottleneck = max(step_deltas, key=lambda s: abs(s.get("delta_sec", 0)), default=None)
    return {
        **data,
        "top_bottleneck_step": top_bottleneck,
    }


@mcp.tool()
async def diagnose_stuck_or_failed_batches(business_date: Optional[str] = None) -> dict[str, Any]:
    """Find all FAILED, STUCK, or PARTIAL_SUCCESS batches for a date and drill into their failing sub-steps."""
    summary = await _api_get("/api/v1/summary", {"business_date": business_date})
    problem_runs = [
        r for r in summary.get("runs", []) if r["status"] in ("FAILED", "STUCK", "PARTIAL_SUCCESS")
    ]
    diagnostics: list[dict[str, Any]] = []
    for run in problem_runs:
        detail = await _api_get(f"/api/v1/batches/{run['batch_run_id']}")
        bad_steps = [s for s in detail.get("steps", []) if s["status"] != "COMPLETED" or s["trades_failed"] > 0]
        diagnostics.append(
            {
                "batch_run_id": run["batch_run_id"],
                "batch_name": run["batch_name"],
                "run_version": run["run_version"],
                "status": run["status"],
                "failure_reason": run["failure_reason"],
                "problem_steps": bad_steps,
            }
        )
    return {
        "business_date": summary["business_date"],
        "problem_count": len(diagnostics),
        "diagnostics": diagnostics,
    }


@mcp.tool()
async def get_batch_workflow_diagram(batch_run_id: str) -> dict[str, Any]:
    """Generate a Mermaid flowchart showing the 6-step workflow status, durations, and where a batch failed or got stuck."""
    detail = await _api_get(f"/api/v1/batches/{batch_run_id}")
    steps = sorted(detail.get("steps", []), key=lambda s: s["step_order"])

    lines = ["flowchart LR"]
    for idx, s in enumerate(steps):
        node_id = f"S{s['step_order']}"
        label = f"{s['step_order']}. {s['step_name']}<br/>{s['status']} - {s['duration_sec']}s"
        if s.get("error_code"):
            label += f"<br/>{s['error_code']}"
        lines.append(f"    {node_id}[{label}]")
        if idx > 0:
            prev_id = f"S{steps[idx - 1]['step_order']}"
            lines.append(f"    {prev_id} --> {node_id}")

    lines.extend(
        [
            "    classDef completed fill:#065f46,stroke:#34d399,color:#ecfdf5",
            "    classDef failed fill:#7f1d1d,stroke:#f87171,color:#fef2f2",
            "    classDef stuck fill:#581c87,stroke:#c084fc,color:#faf5ff",
            "    classDef skipped fill:#1e293b,stroke:#64748b,color:#94a3b8,stroke-dasharray: 4 4",
        ]
    )
    for s in steps:
        cls = s["status"].lower()
        if cls in ("completed", "failed", "stuck", "skipped"):
            lines.append(f"    class S{s['step_order']} {cls}")

    mermaid_code = "\n".join(lines)
    return {
        "batch_run_id": detail["batch_run_id"],
        "batch_name": detail["batch_name"],
        "status": detail["status"],
        "mermaid": f"```mermaid\n{mermaid_code}\n```",
    }


@mcp.tool()
async def rerun_failed_trades(
    batch_run_id: str,
    trade_ids: Optional[list[str]] = None,
    fix_failures: bool = True,
    ctx: Optional[Context] = None,
) -> dict[str, Any]:
    """Trigger a versioned (v2+) re-run for FAILED or STUCK trades in a batch_run_id, emitting MCP progress."""
    if ctx:
        await ctx.info(f"Starting trade re-run for {batch_run_id}")
        await ctx.report_progress(progress=1, total=3)

    result = await _api_post(
        "/api/v1/trades/rerun",
        {
            "batch_run_id": batch_run_id,
            "trade_ids": trade_ids,
            "rerun_trigger": "MANUAL_PATCH",
            "fix_failures": fix_failures,
        },
    )

    if ctx:
        await ctx.report_progress(progress=3, total=3)
        await ctx.info(
            f"Completed re-run of {result['rerun_count']} trades; batch status is now {result['updated_batch_status']}"
        )
    return result


# ---------------------------------------------------------------------------
# Resources (Read-only context URIs)
# ---------------------------------------------------------------------------


@mcp.resource("risk://glossary")
def get_domain_glossary() -> str:
    """Domain glossary explaining batch_name vs batch_run_id, versioning, and risk metrics."""
    return (
        "# Daily Risk Batch Glossary\n\n"
        "- **batch_name**: Constant daily job identifier (e.g., `EOD_VAR_CALC`, `EOD_GREEKS_RISK`).\n"
        "- **batch_run_id**: Unique ID per execution & date (e.g., `RUN-20261210-EOD_VAR_CALC-R1`).\n"
        "- **run_version**: Full-batch re-run counter (`R1` = initial, `R2` = full batch re-run).\n"
        "- **attempt_version**: Trade-level re-run counter (`V1`, `V2`, ...) inside a single `batch_run_id`.\n"
        "- **VaR 99% (`var_99_usd`)**: 99% confidence 10-day Value-at-Risk in USD.\n"
        "- **PV (`pv_usd`)**: Present Value of the trade in USD.\n"
    )


@mcp.resource("risk://failure-codes")
def get_failure_codes_runbook() -> str:
    """Runbook mapping batch and trade failure codes to root causes and remediation."""
    return (
        "# Risk Batch Failure Code Runbook\n\n"
        "| Error Code | Typical Step | Root Cause | Remediation |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| `MISSING_VOL_SURFACE` | `PRICING_VALUATION` | Equity/IR vol surface tenor missing | Patch surface & trigger trade v2 re-run |\n"
        "| `STALE_FX_RATE` | `PRICING_VALUATION` | WM/Reuters 4PM fixing delayed >180s | Refresh FX snapshot & re-run failed trades |\n"
        "| `PRICING_TIMEOUT` | `PRICING_VALUATION` | Monte Carlo exceeded 30s limit | Retry trade on high-memory grid queue |\n"
        "| `INVALID_COUNTERPARTY` | `PRICING_VALUATION` | Missing LEI in reference master | Update counterparty master before re-run |\n"
        "| `CURVE_CALIBRATION_DIVERGED` | `CURVE_CALIBRATION` | CDS hazard bootstrap failed | Fix vendor curve feed & run full batch R2 |\n"
        "| `GRID_WORKER_LOCK_TIMEOUT` | `VAR_AGGREGATION` | Grid worker stopped heartbeating | Release distributed lock & restart aggregation |\n"
    )


@mcp.resource("risk://batches/{batch_run_id}/report")
async def get_batch_markdown_report(batch_run_id: str) -> str:
    """Dynamic markdown summary report for a specific batch_run_id."""
    detail = await _api_get(f"/api/v1/batches/{batch_run_id}")
    lines = [
        f"# Batch Report: {detail['batch_run_id']}",
        f"- **Batch Name**: {detail['batch_name']} (`{detail['definition']['product_line']}`)",
        f"- **Business Date**: {detail['business_date']} | **Run Version**: R{detail['run_version']}",
        f"- **Status**: `{detail['status']}` | **Duration**: {detail['duration_sec']}s (SLA: {detail['definition']['sla_minutes']}m)",
        f"- **Trades**: {detail['success_trades']}/{detail['total_trades']} succeeded, {detail['failed_trades']} failed, {detail['stuck_trades']} stuck",
        "",
        "## Sub-Steps",
        "| # | Step | Status | Duration (s) | Failed Trades | Error |",
        "| :--- | :--- | :--- | ---: | ---: | :--- |",
    ]
    for s in detail.get("steps", []):
        err = s.get("error_code") or "-"
        lines.append(
            f"| {s['step_order']} | {s['step_name']} | {s['status']} | {s['duration_sec']} | {s['trades_failed']} | {err} |"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Prompts (Reusable investigation templates)
# ---------------------------------------------------------------------------


@mcp.prompt()
def investigate_batch_failure(batch_run_id: str) -> str:
    """Structured prompt template for investigating a failed, stuck, or partial-success batch run."""
    return (
        f"Investigate batch run `{batch_run_id}` step by step:\n"
        "1. Call `get_batch_detail` to inspect its status, duration, and ordered sub-steps.\n"
        "2. Read `risk://failure-codes` to interpret any error codes.\n"
        "3. If trades failed or are stuck, call `list_batch_trades` with `status='FAILED'` (or `'STUCK'`) "
        "and check `get_trade_history` for any prior v1/v2 re-runs.\n"
        "4. Summarize root cause, affected books/products, and whether a trade re-run or full batch re-run is needed."
    )


@mcp.prompt()
def dod_regression_review(batch_name: str) -> str:
    """Structured prompt template for analyzing Day-over-Day performance regressions."""
    return (
        f"Perform a Day-over-Day (DoD) regression review for `{batch_name}`:\n"
        "1. Call `compare_batch_dod` for this `batch_name`.\n"
        "2. Identify the `top_bottleneck_step` and quantify the duration delta in seconds and %.\n"
        "3. Check if trade volume or failure counts changed compared to the prior business date.\n"
        "4. Provide a concise executive summary with next steps."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Risk Batch FastMCP server.")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=os.getenv("MCP_TRANSPORT", "stdio"),
        help="MCP transport protocol",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()

    if args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
