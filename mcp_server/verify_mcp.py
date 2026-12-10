"""Standalone educational script to inspect and test the FastMCP server over stdio or HTTP.

Prerequisite: Start the FastAPI server first:
  /Users/dhavalpatel/workspace/venv/py313/bin/uvicorn backend.app.main:app --port 8000

Then run:
  /Users/dhavalpatel/workspace/venv/py313/bin/python -m mcp_server.verify_mcp
"""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_server.server", "--transport", "stdio"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print(f"\n=== MCP Tools ({len(tools.tools)}) ===")
            for t in tools.tools:
                print(f"  - {t.name}: {t.description}")

            resources = await session.list_resources()
            templates = await session.list_resource_templates()
            print(
                f"\n=== MCP Resources ({len(resources.resources)} static, "
                f"{len(templates.resource_templates)} templates) ==="
            )
            for r in resources.resources:
                print(f"  - {r.uri}: {r.name}")
            for rt in templates.resource_templates:
                tmpl_uri = getattr(rt, "uri_template", None) or getattr(rt, "uriTemplate", "")
                print(f"  - {tmpl_uri}: {rt.name}")

            prompts = await session.list_prompts()
            print(f"\n=== MCP Prompts ({len(prompts.prompts)}) ===")
            for p in prompts.prompts:
                print(f"  - {p.name}: {p.description}")

            print("\n=== Reading Resource: risk://glossary ===")
            glossary = await session.read_resource("risk://glossary")
            print(glossary.contents[0].text[:240] + "...")

            print("\n=== Calling Tool: compare_batch_dod(batch_name='EOD_GREEKS_RISK') ===")
            result = await session.call_tool("compare_batch_dod", {"batch_name": "EOD_GREEKS_RISK"})
            print(result.content[0].text[:400] + "...")


if __name__ == "__main__":
    asyncio.run(main())
