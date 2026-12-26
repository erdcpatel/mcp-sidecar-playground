from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from langchain_mcp_adapters.client import MultiServerMCPClient

from agent_orchestrator.deep_agent_runner import stream_deepagent_chat
from agent_orchestrator.langgraph_agent import (
    build_mcp_client_config,
    resume_langgraph_approval,
    stream_langgraph_chat,
)
from backend.app.host.mcp_host import (
    DEFAULT_LLM_MODEL,
    get_mcp_capabilities,
    get_mcp_prompt,
    read_mcp_resource,
    stream_chat_with_mcp,
)

router = APIRouter(prefix="/api/v1", tags=["mcp-host"])


class ChatMessageIn(BaseModel):
    role: str
    content: str


class ChatStreamRequest(BaseModel):
    messages: list[ChatMessageIn]
    model: str = DEFAULT_LLM_MODEL
    transport: str = "stdio"
    mode: Literal["raw", "langgraph", "deepagent"] = "langgraph"
    thread_id: Optional[str] = None
    attach_resources: list[str] = []


class ApprovalRequest(BaseModel):
    thread_id: str
    approved: bool
    model: str = DEFAULT_LLM_MODEL
    transport: str = "stdio"


class PromptGetRequest(BaseModel):
    name: str
    arguments: dict[str, str] = {}
    transport: str = "stdio"


@router.get("/mcp/capabilities")
async def mcp_capabilities(transport: str = Query(default="stdio")):
    """Inspect active MCP tools (across all 3 servers), resources, resource templates, and prompts."""
    try:
        caps = await get_mcp_capabilities(transport=transport)
        # Also include tools from companion MCP servers (infra-ops-mcp & market-data-mcp)
        multi_client = MultiServerMCPClient(build_mcp_client_config(transport))
        all_tools = await multi_client.get_tools()
        caps["tools"] = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": getattr(t, "args_schema", None),
            }
            for t in all_tools
        ]
        caps["servers"] = ["risk-batch-mcp", "infra-ops-mcp", "market-data-mcp"]
        return caps
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to connect to MCP ({transport}): {exc}") from exc


@router.get("/mcp/resources/read")
async def mcp_read_resource(uri: str = Query(...), transport: str = Query(default="stdio")):
    """Read an MCP resource URI directly for inspection."""
    try:
        return await read_mcp_resource(uri=uri, transport=transport)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to read resource {uri}: {exc}") from exc


@router.post("/mcp/prompts/get")
async def mcp_get_prompt(payload: PromptGetRequest):
    """Render an MCP prompt template."""
    try:
        return await get_mcp_prompt(name=payload.name, arguments=payload.arguments, transport=payload.transport)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Failed to get prompt {payload.name}: {exc}") from exc


@router.post("/chat/stream")
async def chat_stream(payload: ChatStreamRequest):
    """Stream AI chat responses and live MCP/Agent trace events over SSE."""
    msgs: list[dict[str, Any]] = [m.model_dump() for m in payload.messages]
    if payload.mode == "langgraph":
        stream = stream_langgraph_chat(
            messages=msgs,
            model=payload.model,
            transport=payload.transport,
            thread_id=payload.thread_id,
            attach_resources=payload.attach_resources,
        )
    elif payload.mode == "deepagent":
        stream = stream_deepagent_chat(
            messages=msgs,
            model=payload.model,
            transport=payload.transport,
            attach_resources=payload.attach_resources,
        )
    else:
        stream = stream_chat_with_mcp(
            messages=msgs,
            model=payload.model,
            transport=payload.transport,
            attach_resources=payload.attach_resources,
        )

    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/chat/approve")
async def chat_approve(payload: ApprovalRequest):
    """Resume a paused LangGraph execution after human-in-the-loop approval or rejection."""
    return StreamingResponse(
        resume_langgraph_approval(
            thread_id=payload.thread_id,
            approved=payload.approved,
            model=payload.model,
            transport=payload.transport,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
