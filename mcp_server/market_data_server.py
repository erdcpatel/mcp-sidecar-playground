import argparse
from typing import Any

from fastmcp import FastMCP

mcp = FastMCP(
    name="market-data-mcp",
    instructions=(
        "Upstream Market Data & Reference Master MCP server. Use to verify whether vol surfaces, "
        "FX fixings, CDS curves, or counterparty LEIs have been patched before re-running risk trades."
    ),
)

_FEED_STATUSES: dict[str, dict[str, Any]] = {
    "EQ_VOL_SURFACE": {
        "feed_name": "EQ_VOL_SURFACE",
        "related_error_code": "MISSING_VOL_SURFACE",
        "status": "PATCHED_AND_HEALTHY",
        "auto_recoverable": True,
        "detail": "5Y/10Y volatility surface tenors patched at 18:22 UTC; safe to re-run affected trades.",
    },
    "WM_FX_4PM": {
        "feed_name": "WM_FX_4PM",
        "related_error_code": "STALE_FX_RATE",
        "status": "HEALTHY",
        "auto_recoverable": True,
        "detail": "WM/Reuters 4PM FX fixing refreshed; safe to re-run affected trades.",
    },
    "CDS_IG_CURVE": {
        "feed_name": "CDS_IG_CURVE",
        "related_error_code": "CURVE_CALIBRATION_DIVERGED",
        "status": "PATCHED_AND_HEALTHY",
        "auto_recoverable": True,
        "detail": "IG_CORP hazard curve vendor feed hotfixed; full R2 batch already succeeded.",
    },
    "COUNTERPARTY_LEI_MASTER": {
        "feed_name": "COUNTERPARTY_LEI_MASTER",
        "related_error_code": "INVALID_COUNTERPARTY",
        "status": "MISSING_LEI_RECORD",
        "auto_recoverable": False,
        "detail": "Counterparty LEI mapping is still missing in Reference Master; manual onboarding required before re-run.",
    },
}


@mcp.tool()
def check_market_data_feed(feed_name: str) -> dict[str, Any]:
    """Check upstream health and auto-recoverability of a market data or reference feed (e.g., EQ_VOL_SURFACE, COUNTERPARTY_LEI_MASTER)."""
    key = feed_name.strip().upper()
    if key in _FEED_STATUSES:
        return _FEED_STATUSES[key]
    for entry in _FEED_STATUSES.values():
        if entry["related_error_code"] == key:
            return entry
    return {"feed_name": feed_name, "status": "UNKNOWN", "available_feeds": list(_FEED_STATUSES.keys())}


@mcp.tool()
def list_all_feed_statuses() -> list[dict[str, Any]]:
    """List health and auto-recoverability for all upstream market data and reference master feeds."""
    return list(_FEED_STATUSES.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Market Data FastMCP server.")
    parser.add_argument("--transport", choices=["stdio", "streamable-http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8003)
    args = parser.parse_args()
    if args.transport == "streamable-http":
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    main()
