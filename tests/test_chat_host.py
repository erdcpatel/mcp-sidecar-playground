import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastmcp import Client

from backend.app.database import create_engine_and_session, get_db
from backend.app.host.mcp_host import stream_chat_with_mcp
from backend.app.main import app
from backend.scripts.seed_db import seed_database
from mcp_server.server import mcp, set_client_factory


class _FakeLLMClient:
    """Simulates a 2-turn Ollama tool-calling conversation."""

    def __init__(self):
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.calls += 1
        if self.calls == 1:
            tc = SimpleNamespace(
                id="call_1",
                function=SimpleNamespace(
                    name="compare_batch_dod",
                    arguments=json.dumps({"batch_name": "EOD_GREEKS_RISK"}),
                ),
            )
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=[tc]))]
            )
        # Second turn: verify tool result was appended to messages
        tool_msgs = [m for m in kwargs["messages"] if m.get("role") == "tool"]
        assert len(tool_msgs) == 1
        assert "PRICING_VALUATION" in tool_msgs[0]["content"]
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content="EOD_GREEKS_RISK slowed down due to PRICING_VALUATION.",
                        tool_calls=[],
                    )
                )
            ]
        )


@pytest.mark.anyio
async def test_mcp_host_tool_calling_loop_and_traces(tmp_path: Path):
    db_path = tmp_path / "test_host.db"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    await seed_database(db_url)

    _, session_factory = create_engine_and_session(db_url)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    set_client_factory(lambda: httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test"))

    @asynccontextmanager
    async def in_process_session(_transport: str):
        async with Client(mcp) as client:
            yield client

    events: list[tuple[str, dict]] = []
    async for raw in stream_chat_with_mcp(
        messages=[{"role": "user", "content": "Why was EOD_GREEKS_RISK slower today?"}],
        model="qwen3:8b",
        transport="stdio",
        attach_resources=["risk://glossary"],
        llm_client=_FakeLLMClient(),
        session_factory=in_process_session,
    ):
        lines = raw.strip().splitlines()
        ev_type = lines[0].replace("event: ", "")
        ev_data = json.loads(lines[1].replace("data: ", ""))
        events.append((ev_type, ev_data))

    app.dependency_overrides.clear()

    trace_types = [d["type"] for t, d in events if t == "trace"]
    assert "mcp_connect" in trace_types
    assert "tools_list" in trace_types
    assert "resource_read" in trace_types
    assert "mcp_tool_call" in trace_types
    assert "mcp_tool_result" in trace_types

    tokens = [d["content"] for t, d in events if t == "token"]
    assert len(tokens) == 1
    assert "PRICING_VALUATION" in tokens[0]
