import json
import os
import sys
import time
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any, Literal, Optional, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Command, interrupt

from agent_orchestrator.knowledge import retrieve_knowledge
from backend.app.host.mcp_host import open_mcp_session

LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")
DEFAULT_LLM_MODEL = os.getenv("LLM_MODEL", "qwen3:8b")
MCP_HTTP_URL = os.getenv("MCP_HTTP_URL", "http://127.0.0.1:8001/mcp")

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = Path(__file__).resolve().parent / "skills"
MUTATING_TOOLS = {"rerun_failed_trades", "release_grid_lock"}

# Shared checkpointer so LangGraph interrupt() / Command(resume=...) works across HTTP requests
_CHECKPOINTER = MemorySaver()


class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    skill_name: str
    skill_text: str
    knowledge_hits: list[dict[str, str]]
    attached_resources: list[dict[str, str]]
    approval_decision: Optional[bool]


def _now_ms() -> int:
    return int(time.perf_counter() * 1000)


def _sse(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data)}\n\n"


def _dicts_to_lc_messages(messages: list[dict[str, Any]]) -> list[BaseMessage]:
    """Convert chat message dicts into LangChain HumanMessage/AIMessage objects."""
    converted: list[BaseMessage] = []
    for m in messages:
        role = m.get("role", "user")
        content = str(m.get("content", ""))
        if role == "assistant":
            converted.append(AIMessage(content=content))
        elif role == "user":
            converted.append(HumanMessage(content=content))
    return converted


async def load_attached_resources(
    attach_resources: Optional[list[str]],
    transport: str = "stdio",
    resource_reader: Optional[Callable[[str, str], Awaitable[dict[str, Any]]]] = None,
) -> list[dict[str, Any]]:
    """Read requested MCP resources in a single session (or via injectable reader) with per-URI timings."""
    uris = [u for u in (attach_resources or []) if u]
    if not uris:
        return []

    loaded: list[dict[str, Any]] = []
    if resource_reader is not None:
        for uri in uris:
            t_res = _now_ms()
            res = await resource_reader(uri, transport)
            text = str(res.get("content", "")) if isinstance(res, dict) else str(res)
            loaded.append({"uri": uri, "content": text, "duration_ms": _now_ms() - t_res})
        return loaded

    async with open_mcp_session(transport) as session:
        for uri in uris:
            t_res = _now_ms()
            res = await session.read_resource(uri)
            contents = getattr(res, "contents", res)
            text = "\n".join(getattr(c, "text", str(c)) for c in contents)
            loaded.append({"uri": uri, "content": text, "duration_ms": _now_ms() - t_res})
    return loaded


def select_skill_name(query: str) -> str:
    """Route user query to the best-matching SOP skill markdown file."""
    q = query.lower()
    if any(k in q for k in ("upstream", "feed", "lock", "ticket", "incident", "heal", "remediate", "safe")):
        return "cross-system-remediation"
    if any(k in q for k in ("diagram", "workflow", "flowchart", "mermaid", "pipeline")):
        return "workflow-visualization"
    if any(k in q for k in ("day-over-day", "dod", "slow", "slower", "bottleneck", "compare")):
        return "dod-regression-review"
    if any(k in q for k in ("rerun", "re-run", "trade", "v1", "v2", "v3", "history", "patch")):
        return "trade-rerun-remediation"
    return "stuck-batch-triage"


def load_skill_text(skill_name: str) -> str:
    path = SKILLS_DIR / f"{skill_name}.md"
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def build_mcp_client_config(transport: str = "stdio") -> dict[str, Any]:
    risk_cfg = (
        {"transport": "streamable_http", "url": MCP_HTTP_URL}
        if transport == "streamable-http"
        else {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "mcp_server.server", "--transport", "stdio"],
            "cwd": str(REPO_ROOT),
        }
    )
    infra_cfg: dict[str, Any] = {
        "transport": "stdio",
        "command": sys.executable,
        "args": ["-m", "mcp_server.infra_ops_server", "--transport", "stdio"],
        "cwd": str(REPO_ROOT),
    }
    state_path = os.getenv("INFRA_OPS_STATE_PATH")
    if state_path:
        env = dict(os.environ)
        env["INFRA_OPS_STATE_PATH"] = str(Path(state_path).expanduser().resolve())
        infra_cfg["env"] = env

    return {
        "risk-batch-mcp": risk_cfg,
        "infra-ops-mcp": infra_cfg,
        "market-data-mcp": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "mcp_server.market_data_server", "--transport", "stdio"],
            "cwd": str(REPO_ROOT),
        },
    }


def _build_langgraph(
    model_with_tools: Any,
    tools_by_name: dict[str, Any],
    checkpointer: Any = None,
):
    """Compile the stateful LangGraph workflow with Skill/Knowledge/Resource injection & HITL approval gate."""

    async def prepare_context(state: AgentState) -> dict[str, Any]:
        last_user = next((m.content for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), "")
        skill_name = select_skill_name(str(last_user))
        skill_text = load_skill_text(skill_name)
        kb_entries = retrieve_knowledge(str(last_user))
        kb_dicts = [{"id": e.id, "title": e.title, "content": e.content} for e in kb_entries]
        return {
            "skill_name": skill_name,
            "skill_text": skill_text,
            "knowledge_hits": kb_dicts,
            "approval_decision": None,
        }

    async def agent_node(state: AgentState) -> dict[str, Any]:
        kb_block = "\n".join(f"- **{k['title']}**: {k['content']}" for k in state.get("knowledge_hits", []))
        res_blocks = "\n\n".join(
            f"--- Attached MCP Resource ({r['uri']}) ---\n{r['content']}"
            for r in state.get("attached_resources", [])
        )
        system_text = (
            "You are an expert Quantitative Risk Operations Analyst orchestrated by LangGraph.\n"
            "- Always use the provided MCP tools to query real batch runs, sub-steps, DoD diffs, and trades.\n"
            "- IMPORTANT: When the user asks about 'today', 'latest', or omits a YYYY-MM-DD date, "
            "OMIT `business_date` so tools automatically return the latest date in the DB. Never invent a date.\n"
            "- When returning a Mermaid workflow diagram from `get_batch_workflow_diagram`, include the ```mermaid ... ``` block verbatim.\n\n"
            f"--- Active Skill ({state.get('skill_name', '')}) ---\n{state.get('skill_text', '')}\n\n"
            f"--- Retrieved Local Knowledge ---\n{kb_block or 'None'}\n"
        )
        if res_blocks:
            system_text += f"\n{res_blocks}\n"
        response = await model_with_tools.ainvoke([SystemMessage(content=system_text), *state["messages"]])
        return {"messages": [response]}

    def route_after_agent(state: AgentState) -> Literal["approval_gate", "tool_node", "__end__"]:
        last = state["messages"][-1]
        tool_calls = getattr(last, "tool_calls", None) or []
        if not tool_calls:
            return END
        if any(tc["name"] in MUTATING_TOOLS for tc in tool_calls):
            return "approval_gate"
        return "tool_node"

    async def approval_gate(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        tool_calls = getattr(last, "tool_calls", None) or []
        decision = interrupt(
            {
                "message": "Human approval required before executing mutating MCP tool(s).",
                "tool_calls": [{"name": tc["name"], "args": tc["args"]} for tc in tool_calls],
            }
        )
        approved = bool(decision.get("approved", False)) if isinstance(decision, dict) else bool(decision)
        return {"approval_decision": approved}

    def route_after_approval(state: AgentState) -> Literal["tool_node", "reject_node"]:
        return "tool_node" if state.get("approval_decision") else "reject_node"

    async def reject_node(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        tool_calls = getattr(last, "tool_calls", None) or []
        msgs = [
            ToolMessage(
                tool_call_id=tc["id"],
                name=tc["name"],
                content=json.dumps({"status": "CANCELLED", "reason": "Analyst rejected the mutating action."}),
            )
            for tc in tool_calls
        ]
        return {"messages": msgs}

    async def tool_node(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        tool_calls = getattr(last, "tool_calls", None) or []
        results: list[ToolMessage] = []
        for tc in tool_calls:
            tool = tools_by_name.get(tc["name"])
            if tool is None:
                results.append(
                    ToolMessage(
                        tool_call_id=tc["id"],
                        name=tc["name"],
                        content=f"Unknown tool: {tc['name']}",
                        additional_kwargs={"duration_ms": 0},
                    )
                )
                continue
            t_tool = _now_ms()
            out = await tool.ainvoke(tc["args"])
            tool_ms = _now_ms() - t_tool
            content = out if isinstance(out, str) else json.dumps(out, default=str)
            results.append(
                ToolMessage(
                    tool_call_id=tc["id"],
                    name=tc["name"],
                    content=content,
                    additional_kwargs={"duration_ms": tool_ms},
                )
            )
        return {"messages": results}

    builder = StateGraph(AgentState)
    builder.add_node("prepare_context", prepare_context)
    builder.add_node("agent_node", agent_node)
    builder.add_node("approval_gate", approval_gate)
    builder.add_node("reject_node", reject_node)
    builder.add_node("tool_node", tool_node)

    builder.add_edge(START, "prepare_context")
    builder.add_edge("prepare_context", "agent_node")
    builder.add_conditional_edges("agent_node", route_after_agent)
    builder.add_conditional_edges("approval_gate", route_after_approval)
    builder.add_edge("tool_node", "agent_node")
    builder.add_edge("reject_node", "agent_node")

    return builder.compile(checkpointer=checkpointer or _CHECKPOINTER)


async def _stream_graph_execution(
    graph: Any,
    graph_input: Any,
    config: dict[str, Any],
    model: str,
) -> AsyncGenerator[str, None]:
    tool_call_count = 0
    turns = 0
    final_text = ""
    tid = config["configurable"]["thread_id"]
    t_step = _now_ms()

    async for chunk in graph.astream(graph_input, config=config, stream_mode="updates"):
        node_ms = _now_ms() - t_step
        for node_name, update in chunk.items():
            if node_name == "__interrupt__":
                intr_val = update[0].value if update else {}
                yield _sse(
                    "trace",
                    {
                        "type": "graph_node",
                        "duration_ms": node_ms,
                        "payload": {"node": "approval_gate", "status": "interrupted"},
                    },
                )
                yield _sse(
                    "approval_required",
                    {
                        "thread_id": tid,
                        "message": intr_val.get("message", "Approval required"),
                        "tool_calls": intr_val.get("tool_calls", []),
                    },
                )
                return

            yield _sse(
                "trace",
                {
                    "type": "graph_node",
                    "duration_ms": node_ms,
                    "payload": {"node": node_name},
                },
            )

            if node_name == "prepare_context":
                yield _sse(
                    "trace",
                    {
                        "type": "skill_loaded",
                        "duration_ms": node_ms,
                        "payload": {"skill": update.get("skill_name")},
                    },
                )
                if update.get("knowledge_hits"):
                    yield _sse(
                        "trace",
                        {
                            "type": "knowledge_hit",
                            "duration_ms": node_ms,
                            "payload": {"entries": [k["title"] for k in update["knowledge_hits"]]},
                        },
                    )

            elif node_name == "agent_node":
                turns += 1
                msg = update["messages"][-1]
                tcs = getattr(msg, "tool_calls", None) or []
                if tcs:
                    for tc in tcs:
                        tool_call_count += 1
                        yield _sse(
                            "trace",
                            {
                                "type": "mcp_tool_call",
                                "duration_ms": node_ms,
                                "payload": {"turn": turns, "tool": tc["name"], "arguments": tc["args"]},
                            },
                        )
                else:
                    final_text = str(msg.content or "")
                    yield _sse(
                        "trace",
                        {
                            "type": "llm_response",
                            "duration_ms": node_ms,
                            "payload": {"turn": turns, "model": model, "chars": len(final_text)},
                        },
                    )

            elif node_name == "tool_node":
                for tm in update.get("messages", []):
                    tm_ms = int(getattr(tm, "additional_kwargs", {}).get("duration_ms", node_ms))
                    yield _sse(
                        "trace",
                        {
                            "type": "mcp_tool_result",
                            "duration_ms": tm_ms,
                            "payload": {
                                "tool": getattr(tm, "name", "mcp_tool"),
                                "preview": str(tm.content)[:4000],
                            },
                        },
                    )
        t_step = _now_ms()

    if final_text:
        yield _sse("token", {"content": final_text})
    yield _sse("done", {"thread_id": tid, "total_turns": turns, "total_tool_calls": tool_call_count})


async def stream_langgraph_chat(
    messages: list[dict[str, Any]],
    model: str = DEFAULT_LLM_MODEL,
    transport: str = "stdio",
    thread_id: Optional[str] = None,
    attach_resources: Optional[list[str]] = None,
    llm: Optional[Any] = None,
    mcp_tools: Optional[list[Any]] = None,
    resource_reader: Optional[Callable[[str, str], Awaitable[dict[str, Any]]]] = None,
    checkpointer: Optional[Any] = None,
) -> AsyncGenerator[str, None]:
    """Run a user query through the LangGraph + Skills + Knowledge + MCP orchestrator."""
    tid = thread_id or str(uuid.uuid4())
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
                "payload": {"transport": transport, "orchestrator": "langgraph", "thread_id": tid},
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

        chat_llm = llm or ChatOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY, model=model, temperature=0.1)
        model_with_tools = chat_llm.bind_tools(tools)
        tools_by_name = {t.name: t for t in tools}
        graph = _build_langgraph(model_with_tools, tools_by_name, checkpointer=checkpointer)

        config = {"configurable": {"thread_id": tid}}
        existing_state = graph.get_state(config)
        existing_msgs = (existing_state.values or {}).get("messages", []) if existing_state else []

        if existing_msgs:
            last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
            input_messages: list[BaseMessage] = [HumanMessage(content=last_user)]
        else:
            input_messages = _dicts_to_lc_messages(messages)

        graph_input: dict[str, Any] = {
            "messages": input_messages,
            "attached_resources": [{"uri": r["uri"], "content": r["content"]} for r in loaded_resources],
        }

        async for ev in _stream_graph_execution(graph, graph_input, config, model):
            yield ev

    except BaseException as exc:
        err = exc
        while hasattr(err, "exceptions") and err.exceptions:
            err = err.exceptions[0]
        yield _sse("error", {"message": f"{type(err).__name__}: {err}"})


async def resume_langgraph_approval(
    thread_id: str,
    approved: bool,
    model: str = DEFAULT_LLM_MODEL,
    transport: str = "stdio",
    llm: Optional[Any] = None,
    mcp_tools: Optional[list[Any]] = None,
    checkpointer: Optional[Any] = None,
) -> AsyncGenerator[str, None]:
    """Resume a paused LangGraph execution after the analyst approves or rejects a mutating tool."""
    try:
        if mcp_tools is None:
            client = MultiServerMCPClient(build_mcp_client_config(transport))
            tools = await client.get_tools()
        else:
            tools = mcp_tools
        chat_llm = llm or ChatOpenAI(base_url=LLM_BASE_URL, api_key=LLM_API_KEY, model=model, temperature=0.1)
        graph = _build_langgraph(chat_llm.bind_tools(tools), {t.name: t for t in tools}, checkpointer=checkpointer)
        config = {"configurable": {"thread_id": thread_id}}

        async for ev in _stream_graph_execution(
            graph,
            Command(resume={"approved": approved}),
            config,
            model,
        ):
            yield ev
    except BaseException as exc:
        err = exc
        while hasattr(err, "exceptions") and err.exceptions:
            err = err.exceptions[0]
        yield _sse("error", {"message": f"{type(err).__name__}: {err}"})
