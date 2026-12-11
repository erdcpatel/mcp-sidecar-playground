import json
import os
import sys
import time
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client
from openai import AsyncOpenAI

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")
DEFAULT_LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:8b")
MCP_HTTP_URL = os.getenv("MCP_HTTP_URL", "http://127.0.0.1:8001/mcp")
REPO_ROOT = str(Path(__file__).resolve().parents[3])
MAX_TOOL_TURNS = 6

SYSTEM_PROMPT = (
    "You are an expert Quantitative Risk Operations Analyst inside the MCP Sidecar Playground. "
    "You have access to MCP tools and resources for Daily Batch Finance Risk Calculations.\n"
    "- Always use the provided tools to look up real batch runs, sub-steps, Day-over-Day comparisons, "
    "and trade execution versions rather than guessing.\n"
    "- IMPORTANT: When the user asks about 'today', 'latest', or does not specify a YYYY-MM-DD date, "
    "OMIT the `business_date` parameter (leave it unset) so the tools automatically query the latest date in the database. Never invent a date.\n"
    "- When the user asks for a workflow, pipeline, or diagram of a batch, call `get_batch_workflow_diagram` "
    "and include the returned ```mermaid ... ``` block verbatim in your answer.\n"
    "- Present numeric findings clearly using concise markdown tables and bullet points.\n"
    "- When explaining error codes or domain terms, reference the exact codes returned by the tools."
)


def _now_ms() -> int:
    return int(time.perf_counter() * 1000)


@asynccontextmanager
async def open_mcp_session(transport: str = "stdio") -> AsyncGenerator[ClientSession, None]:
    """Open an MCP ClientSession over stdio (child process) or streamable-http."""
    if transport == "streamable-http":
        async with streamable_http_client(MCP_HTTP_URL) as (read, write, *_):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session
    else:
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server.server", "--transport", "stdio"],
            cwd=REPO_ROOT,
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                yield session


def mcp_tools_to_openai(tools: list[Any]) -> list[dict[str, Any]]:
    """Convert MCP Tool definitions into OpenAI-compatible function tool schemas."""
    openai_tools: list[dict[str, Any]] = []
    for t in tools:
        schema = (
            getattr(t, "input_schema", None)
            or getattr(t, "inputSchema", None)
            or {"type": "object", "properties": {}}
        )
        openai_tools.append(
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description or "",
                    "parameters": schema,
                },
            }
        )
    return openai_tools


async def get_mcp_capabilities(
    transport: str = "stdio",
    session_factory: Callable[[str], Any] = open_mcp_session,
) -> dict[str, Any]:
    """Discover tools, resources, resource templates, and prompts from the MCP server."""
    async with session_factory(transport) as session:
        tools_res = await session.list_tools()
        resources_res = await session.list_resources()
        templates_res = await session.list_resource_templates()
        prompts_res = await session.list_prompts()

        return {
            "transport": transport,
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": getattr(t, "input_schema", None) or getattr(t, "inputSchema", None),
                }
                for t in tools_res.tools
            ],
            "resources": [
                {
                    "uri": str(r.uri),
                    "name": r.name,
                    "description": r.description,
                }
                for r in resources_res.resources
            ],
            "resource_templates": [
                {
                    "uri_template": str(getattr(rt, "uri_template", None) or getattr(rt, "uriTemplate", "")),
                    "name": rt.name,
                    "description": rt.description,
                }
                for rt in (
                    getattr(templates_res, "resource_templates", None)
                    or getattr(templates_res, "resourceTemplates", None)
                    or []
                )
            ],
            "prompts": [
                {
                    "name": p.name,
                    "description": p.description,
                    "arguments": [
                        {"name": a.name, "description": a.description, "required": a.required}
                        for a in (p.arguments or [])
                    ],
                }
                for p in prompts_res.prompts
            ],
        }


async def read_mcp_resource(
    uri: str,
    transport: str = "stdio",
    session_factory: Callable[[str], Any] = open_mcp_session,
) -> dict[str, Any]:
    """Read an MCP resource URI and return its text contents."""
    async with session_factory(transport) as session:
        res = await session.read_resource(uri)
        texts = [getattr(c, "text", str(c)) for c in res.contents]
        return {"uri": uri, "content": "\n".join(texts)}


async def get_mcp_prompt(
    name: str,
    arguments: Optional[dict[str, str]] = None,
    transport: str = "stdio",
    session_factory: Callable[[str], Any] = open_mcp_session,
) -> dict[str, Any]:
    """Render an MCP prompt template with the given arguments."""
    async with session_factory(transport) as session:
        res = await session.get_prompt(name, arguments or {})
        messages = [
            {"role": m.role, "content": getattr(m.content, "text", str(m.content))}
            for m in res.messages
        ]
        return {"name": name, "messages": messages}


def _sse_event(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


async def stream_chat_with_mcp(
    messages: list[dict[str, Any]],
    model: str = DEFAULT_LLM_MODEL,
    transport: str = "stdio",
    attach_resources: Optional[list[str]] = None,
    llm_client: Optional[AsyncOpenAI] = None,
    session_factory: Callable[[str], Any] = open_mcp_session,
) -> AsyncGenerator[str, None]:
    """Run the MCP Host + Local LLM tool-calling loop and yield SSE events (trace, token, done, error)."""
    client = llm_client or AsyncOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY)
    total_tool_calls = 0

    try:
        t0 = _now_ms()
        async with session_factory(transport) as session:
            yield _sse_event(
                "trace",
                {
                    "type": "mcp_connect",
                    "duration_ms": _now_ms() - t0,
                    "payload": {"transport": transport, "status": "initialized"},
                },
            )

            # 1. Tool Discovery
            t_tools = _now_ms()
            tools_res = await session.list_tools()
            tools_list = getattr(tools_res, "tools", tools_res)
            openai_tools = mcp_tools_to_openai(tools_list)
            yield _sse_event(
                "trace",
                {
                    "type": "tools_list",
                    "duration_ms": _now_ms() - t_tools,
                    "payload": {"tool_count": len(openai_tools), "tools": [t.name for t in tools_list]},
                },
            )

            # 2. Optional Attached MCP Resources
            sys_prompt = SYSTEM_PROMPT
            for uri in attach_resources or []:
                t_res = _now_ms()
                res = await session.read_resource(uri)
                contents = getattr(res, "contents", res)
                text = "\n".join(getattr(c, "text", str(c)) for c in contents)
                sys_prompt += f"\n\n--- Attached MCP Resource ({uri}) ---\n{text}"
                yield _sse_event(
                    "trace",
                    {
                        "type": "resource_read",
                        "duration_ms": _now_ms() - t_res,
                        "payload": {"uri": uri, "chars": len(text)},
                    },
                )

            conversation: list[dict[str, Any]] = [{"role": "system", "content": sys_prompt}, *messages]

            # 3. Multi-turn LLM <-> MCP Tool Loop
            for turn in range(1, MAX_TOOL_TURNS + 1):
                t_llm = _now_ms()
                yield _sse_event(
                    "trace",
                    {
                        "type": "llm_request",
                        "duration_ms": 0,
                        "payload": {"turn": turn, "model": model, "message_count": len(conversation)},
                    },
                )

                response = await client.chat.completions.create(
                    model=model,
                    messages=conversation,
                    tools=openai_tools,
                    tool_choice="auto",
                    temperature=0.1,
                )
                llm_ms = _now_ms() - t_llm
                choice = response.choices[0].message

                tool_calls = getattr(choice, "tool_calls", None) or []
                if not tool_calls:
                    content = choice.content or ""
                    yield _sse_event(
                        "trace",
                        {
                            "type": "llm_response",
                            "duration_ms": llm_ms,
                            "payload": {"turn": turn, "tool_calls": 0, "chars": len(content)},
                        },
                    )
                    yield _sse_event("token", {"content": content})
                    yield _sse_event("done", {"total_turns": turn, "total_tool_calls": total_tool_calls})
                    return

                # Record assistant message with tool_calls
                conversation.append(
                    {
                        "role": "assistant",
                        "content": choice.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {
                                    "name": tc.function.name,
                                    "arguments": tc.function.arguments,
                                },
                            }
                            for tc in tool_calls
                        ],
                    }
                )

                for tc in tool_calls:
                    total_tool_calls += 1
                    fn_name = tc.function.name
                    try:
                        fn_args = json.loads(tc.function.arguments) if tc.function.arguments else {}
                    except json.JSONDecodeError:
                        fn_args = {}

                    yield _sse_event(
                        "trace",
                        {
                            "type": "mcp_tool_call",
                            "duration_ms": llm_ms,
                            "payload": {"turn": turn, "tool": fn_name, "arguments": fn_args},
                        },
                    )

                    t_call = _now_ms()
                    call_result = await session.call_tool(fn_name, fn_args)
                    call_content = getattr(call_result, "content", call_result)
                    result_text = "\n".join(getattr(c, "text", str(c)) for c in call_content)
                    call_ms = _now_ms() - t_call

                    yield _sse_event(
                        "trace",
                        {
                            "type": "mcp_tool_result",
                            "duration_ms": call_ms,
                            "payload": {
                                "turn": turn,
                                "tool": fn_name,
                                "is_error": bool(getattr(call_result, "isError", False)),
                                "preview": result_text[:4000],
                            },
                        },
                    )

                    conversation.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": result_text,
                        }
                    )

            yield _sse_event(
                "token",
                {"content": "Reached maximum tool-calling turns. Please refine your question."},
            )
            yield _sse_event("done", {"total_turns": MAX_TOOL_TURNS, "total_tool_calls": total_tool_calls})

    except BaseException as exc:
        # Unwrap nested TaskGroup / ExceptionGroup errors so the UI shows the root cause
        err = exc
        while hasattr(err, "exceptions") and err.exceptions:
            err = err.exceptions[0]
        yield _sse_event("error", {"message": f"{type(err).__name__}: {err}"})
