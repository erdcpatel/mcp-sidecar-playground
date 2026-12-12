from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any, Optional

from deepagents import create_deep_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI

from agent_orchestrator.knowledge import retrieve_knowledge
from agent_orchestrator.langgraph_agent import (
    DEFAULT_LLM_MODEL,
    LLM_API_KEY,
    LLM_BASE_URL,
    _dicts_to_lc_messages,
    _now_ms,
    _sse,
    build_mcp_client_config,
    load_attached_resources,
    load_skill_text,
    select_skill_name,
)


async def stream_deepagent_chat(
    messages: list[dict[str, Any]],
    model: str = DEFAULT_LLM_MODEL,
    transport: str = "stdio",
    attach_resources: Optional[list[str]] = None,
    llm: Optional[Any] = None,
    mcp_tools: Optional[list[Any]] = None,
    resource_reader: Optional[Callable[[str, str], Awaitable[dict[str, Any]]]] = None,
) -> AsyncGenerator[str, None]:
    """Run a user query through DeepAgents (planning + virtual filesystem + MCP tools)."""
    try:
        t0 = _now_ms()
        if mcp_tools is None:
            client = MultiServerMCPClient(build_mcp_client_config(transport))
            tools = await client.get_tools()
        else:
            tools = mcp_tools
        connect_ms = _now_ms() - t0
        yield _sse(
            "trace",
            {
                "type": "mcp_connect",
                "duration_ms": connect_ms,
                "payload": {"transport": transport, "orchestrator": "deepagent"},
            },
        )
        yield _sse(
            "trace",
            {
                "type": "tools_list",
                "duration_ms": connect_ms,
                "payload": {"tool_count": len(tools), "tools": [t.name for t in tools]},
            },
        )

        loaded_resources = await load_attached_resources(
            attach_resources=attach_resources,
            transport=transport,
            resource_reader=resource_reader,
        )
        for r in loaded_resources:
            yield _sse(
                "trace",
                {
                    "type": "resource_read",
                    "duration_ms": r["duration_ms"],
                    "payload": {"uri": r["uri"], "chars": len(r["content"])},
                },
            )

        t_ctx = _now_ms()
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        skill_name = select_skill_name(last_user)
        skill_text = load_skill_text(skill_name)
        kb_hits = retrieve_knowledge(last_user)
        ctx_ms = _now_ms() - t_ctx

        yield _sse("trace", {"type": "skill_loaded", "duration_ms": ctx_ms, "payload": {"skill": skill_name}})
        if kb_hits:
            yield _sse(
                "trace",
                {"type": "knowledge_hit", "duration_ms": ctx_ms, "payload": {"entries": [k.title for k in kb_hits]}},
            )

        kb_block = "\n".join(f"- **{k.title}**: {k.content}" for k in kb_hits)
        res_blocks = "\n\n".join(
            f"--- Attached MCP Resource ({r['uri']}) ---\n{r['content']}" for r in loaded_resources
        )
        sys_prompt = (
            "You are a Quantitative Risk Operations Analyst powered by DeepAgents.\n"
            "- Use the MCP risk tools to query real batch data. Omit `business_date` when asked about today.\n"
            "- Include ```mermaid ... ``` verbatim if returned by `get_batch_workflow_diagram`.\n\n"
            f"--- Active Skill ({skill_name}) ---\n{skill_text}\n\n"
            f"--- Retrieved Knowledge ---\n{kb_block or 'None'}\n"
        )
        if res_blocks:
            sys_prompt += f"\n{res_blocks}\n"

        chat_llm = llm or ChatOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY, model=model, temperature=0.1)
        agent = create_deep_agent(model=chat_llm, tools=tools, system_prompt=sys_prompt)

        lc_messages = _dicts_to_lc_messages(messages)
        final_text = ""
        turns = 0
        tool_calls_count = 0
        t_step = _now_ms()
        async for update in agent.astream({"messages": lc_messages}, stream_mode="updates"):
            node_ms = _now_ms() - t_step
            for node_name, payload in update.items():
                yield _sse("trace", {"type": "graph_node", "duration_ms": node_ms, "payload": {"node": node_name}})
                msgs = payload.get("messages", []) if isinstance(payload, dict) else []
                for msg in msgs:
                    if isinstance(msg, AIMessage):
                        turns += 1
                        tcs = getattr(msg, "tool_calls", None) or []
                        if tcs:
                            for tc in tcs:
                                tool_calls_count += 1
                                yield _sse(
                                    "trace",
                                    {
                                        "type": "mcp_tool_call",
                                        "duration_ms": node_ms,
                                        "payload": {"turn": turns, "tool": tc["name"], "arguments": tc["args"]},
                                    },
                                )
                        elif msg.content:
                            final_text = str(msg.content)
                            yield _sse(
                                "trace",
                                {
                                    "type": "llm_response",
                                    "duration_ms": node_ms,
                                    "payload": {"turn": turns, "model": model, "chars": len(final_text)},
                                },
                            )
                    elif isinstance(msg, ToolMessage):
                        yield _sse(
                            "trace",
                            {
                                "type": "mcp_tool_result",
                                "duration_ms": node_ms,
                                "payload": {
                                    "tool": getattr(msg, "name", "tool"),
                                    "preview": str(msg.content)[:4000],
                                },
                            },
                        )
            t_step = _now_ms()

        if final_text:
            yield _sse("token", {"content": final_text})
        yield _sse("done", {"total_turns": turns, "total_tool_calls": tool_calls_count})

    except BaseException as exc:
        err = exc
        while hasattr(err, "exceptions") and err.exceptions:
            err = err.exceptions[0]
        yield _sse("error", {"message": f"{type(err).__name__}: {err}"})
