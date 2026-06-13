"""
FastAPI server for the RAG Agent web UI.
Provides chat endpoints with SSE streaming for the React frontend.
"""

import json
import sys
from pathlib import Path
from typing import Generator

# Ensure project root is on the path
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from src.core.config import (
    DEEPSEEK_CHAT_MODEL,
    DEEPSEEK_REASONER_MODEL,
)
from src.engine.agent import RAGAgent

# ── Global agent instance ───────────────────────────────────────────────────

_agent: RAGAgent = None


def get_agent(model: str = DEEPSEEK_CHAT_MODEL) -> RAGAgent:
    """Get or create the global RAG agent singleton."""
    global _agent
    if _agent is None:
        try:
            _agent = RAGAgent(model=model)
        except ValueError as e:
            raise HTTPException(status_code=500, detail=str(e))
    return _agent


# ── Pydantic models ─────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=10000)
    use_history: bool = Field(default=True)
    model: str = Field(default="chat")  # "chat" or "reasoner"


class Source(BaseModel):
    text: str
    score: float
    metadata: dict


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict]


class HealthResponse(BaseModel):
    status: str
    index_loaded: bool
    model: str


# ── FastAPI app ─────────────────────────────────────────────────────────────

app = FastAPI(
    title="Academic RAG Agent",
    description="RAG-powered Q&A system for academic textbooks and course PPTs",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Endpoints ───────────────────────────────────────────────────────────────

@app.get("/api/health", response_model=HealthResponse)
def health():
    """Health check + index status."""
    try:
        agent = get_agent()
        agent._ensure_index_loaded()
        index_loaded = True
    except RuntimeError:
        index_loaded = False

    return HealthResponse(
        status="ok",
        index_loaded=index_loaded,
        model=getattr(_agent, "model", DEEPSEEK_CHAT_MODEL) if _agent else DEEPSEEK_CHAT_MODEL,
    )


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """Non-streaming RAG query. Returns answer + sources as JSON."""
    try:
        model = DEEPSEEK_REASONER_MODEL if request.model == "reasoner" else DEEPSEEK_CHAT_MODEL
        agent = get_agent(model)
        sources = agent.get_retrieval_context(request.question)
        answer = agent.query(request.question, use_history=request.use_history)
        return ChatResponse(answer=answer, sources=sources)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"RAG pipeline error: {e}")


@app.post("/api/chat/stream")
def chat_stream(request: ChatRequest):
    """Streaming RAG query via SSE. Sends sources first, then tokens."""
    try:
        model = DEEPSEEK_REASONER_MODEL if request.model == "reasoner" else DEEPSEEK_CHAT_MODEL
        agent = get_agent(model)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    def event_generator() -> Generator[dict, None, None]:
        try:
            # Step 1: Retrieve sources
            sources = agent.get_retrieval_context(request.question)
            yield {
                "event": "sources",
                "data": json.dumps(sources, ensure_ascii=False),
            }

            # Step 2: Stream tokens
            for token in agent.query_stream(request.question, use_history=request.use_history):
                yield {
                    "event": "token",
                    "data": token,
                }

            yield {"event": "done", "data": "{}"}

        except Exception as e:
            yield {
                "event": "error",
                "data": json.dumps({"message": str(e)}, ensure_ascii=False),
            }

    return EventSourceResponse(event_generator())


@app.post("/api/clear")
def clear_history():
    """Reset the multi-turn conversation history."""
    global _agent
    if _agent is not None:
        _agent.clear_history()
    return {"status": "ok"}


# ── Serve frontend static files in production ──────────────────────────────

frontend_dist = Path(__file__).parent / "frontend" / "dist"
_frontend_available = frontend_dist.exists()



# ── Serve frontend static files (mounted last so API routes take priority) ──

if _frontend_available:
    from starlette.staticfiles import StaticFiles as StarletteStaticFiles
    from starlette.responses import FileResponse

    # Mount /assets explicitly for hashed JS/CSS/fonts
    app.mount("/assets", StarletteStaticFiles(directory=str(frontend_dist / "assets")))

    # Root → index.html (SPA entry)
    @app.get("/")
    async def _spa_root():
        return FileResponse(frontend_dist / "index.html")

    # Catch-all → serve static files, fallback to index.html for SPA routing
    @app.get("/{full_path:path}")
    async def _spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404)
        file_path = frontend_dist / full_path
        if file_path.exists():
            return FileResponse(file_path)
        return FileResponse(frontend_dist / "index.html")


# ── Entry point ─────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
