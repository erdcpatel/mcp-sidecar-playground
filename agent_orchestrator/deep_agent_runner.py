import time
from collections.abc import AsyncGenerator
from typing import Any

from deepagents import create_deep_agent
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI

from agent_orchestrator.knowledge import retrieve_knowledge
from agent_orchestrator.langgraph_agent import (
    DEFAULT_LLM_MODEL,
    LLM_API_KEY,
    LLM_BASE_URL,
    _now_ms,
    _sse,
    build_mcp_client_config,
    load_skill_text,
    select_skill_name,
)


async def stream_deepagent_chat(
    messages: list[dict[str, Any]],
    model: str = DEFAULT_LLM_MODEL,
    transport: str = "stdio",
) -> AsyncGenerator[str, None]:
    """Run a user query through DeepAgents (planning + virtual filesystem + MCP tools)."""
    try:
        t0 = _now_ms()
        client = MultiServerMCPClient(build_mcp_client_config(transport))
        mcp_tools = await client.get_tools()
        yield _sse(
            "trace",
            {
                "type": "mcp_connect",
                "duration_ms": _now_ms() - t0,
                "payload": {"transport": transport, "orchestrator": "deepagent"},
            },
        )
        yield _sse(
            "trace",
            {
                "type": "tools_list",
                "duration_ms": 1,
                "payload": {"tool_count": len(mcp_tools), "tools": [t.name for t in mcp_tools]},
            },
        )

        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        skill_name = select_skill_name(last_user)
        skill_text = load_skill_text(skill_name)
        kb_hits = retrieve_knowledge(last_user)

        yield _sse("trace", {"type": "skill_loaded", "duration_ms": 1, "payload": {"skill": skill_name}})
        if kb_hits:
            yield _sse(
                "trace",
                {"type": "knowledge_hit", "duration_ms": 1, "payload": {"entries": [k.title for k in kb_hits]}},
            )

        kb_block = "\n".join(f"- **{k.title}**: {k.content}" for k in kb_hits)
        sys_prompt = (
            "You are a Quantitative Risk Operations Analyst powered by DeepAgents.\n"
            "- Use the MCP risk tools to query real batch data. Omit `business_date` when asked about today.\n"
            "- Include ```mermaid ... ``` verbatim if returned by `get_batch_workflow_diagram`.\n\n"
            f"--- Active Skill ({skill_name}) ---\n{skill_text}\n\n"
            f"--- Retrieved Knowledge ---\n{kb_block or 'None'}\n"
        )

        llm = ChatOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY, model=model, temperature=0.1)
        agent = create_deep_agent(model=llm, tools=mcp_tools, system_prompt=sys_prompt)

        final_text = ""
        turns = 0
        tool_calls_count = 0
        async for update in agent.astream({"messages": [HumanMessage(content=last_user)]}, stream_mode="updates"):
            for node_name, payload in update.items():
                yield _sse("trace", {"type": "graph_node", "duration_ms": 0, "payload": {"node": node_name}})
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
                                        "duration_ms": 0,
                                        "payload": {"turn": turns, "tool": tc["name"], "arguments": tc["args"]},
                                    },
                                )
                        elif msg.content:
                            final_text = str(msg.content)
                    elif isinstance(msg, ToolMessage):
                        yield _sse(
                            "trace",
                            {
                                "type": "mcp_tool_result",
                                "duration_ms": 0,
                                "payload": {
                                    "tool": getattr(msg, "name", "tool"),
                                    "preview": str(msg.content)[:4000],
                                },
                            },
                        )

        if final_text:
            yield _sse("token", {"content": final_text})
        yield _sse("done", {"total_turns": turns, "total_tool_calls": tool_calls_count})

    except BaseException as exc:
        err = exc
        while hasattr(err, "exceptions") and err.exceptions:
            err = err.exceptions[0]
        yield _sse("error", {"message": f"{type(err).__name__}: {err}"})
