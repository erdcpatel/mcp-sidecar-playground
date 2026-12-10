from typing import Any, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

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
    attach_resources: list[str] = []


class PromptGetRequest(BaseModel):
    name: str
    arguments: dict[str, str] = {}
    transport: str = "stdio"


@router.get("/mcp/capabilities")
async def mcp_capabilities(transport: str = Query(default="stdio")):
    """Inspect active MCP tools, resources, resource templates, and prompts."""
    try:
        return await get_mcp_capabilities(transport=transport)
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
    """Stream AI chat responses and live MCP protocol trace events over SSE."""
    msgs: list[dict[str, Any]] = [m.model_dump() for m in payload.messages]
    return StreamingResponse(
        stream_chat_with_mcp(
            messages=msgs,
            model=payload.model,
            transport=payload.transport,
            attach_resources=payload.attach_resources,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
