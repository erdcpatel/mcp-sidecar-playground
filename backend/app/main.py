from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.routers import batches, chat, summary, trades

app = FastAPI(
    title="MCP Sidecar Playground — Risk Batch API",
    version="0.1.0",
    description="Domain REST API + MCP Host for Daily Batch Finance Risk Calculations, paired with FastMCP & Ollama.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(summary.router)
app.include_router(batches.router)
app.include_router(trades.router)
app.include_router(chat.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
