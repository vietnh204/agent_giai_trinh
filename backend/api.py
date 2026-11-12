"""FastAPI Backend Server with Token Streaming for Driver Appeal Assistant.

Provides:
- POST /api/chat/stream : Server-Sent Events (SSE) streaming token-by-token in real-time.
- POST /api/chat        : Standard non-streaming JSON response.
- GET  /health          : Service health check and loaded models information.
"""
from __future__ import annotations

import json
import logging
from typing import AsyncGenerator

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from typing import Any
from backend.config import Settings, get_settings
from backend.chatbot_rag.pipeline import ChatbotRAGPipeline
from backend.db import ChatRepository
from backend.tracing import flush as tracing_flush
from backend.tracing import init_langfuse
from schemas.chatbot import (
    ChatMessage,
    ChatSessionHistoryResponse,
    ChatSessionInfo,
    ChatbotQueryRequest,
    ChatbotResponse,
    ChatbotStreamChunk,
    ChatbotStreamChunkType,
    MessageRole,
)

logger = logging.getLogger(__name__)

settings = get_settings()

app = FastAPI(
    title="Trợ lý AI Thẩm định & Giải trình Tài xế - Backend API",
    description="Backend API hỗ trợ tra cứu quy chế, giải đáp chính sách vi phạm với token streaming.",
    version="1.0.0",
)

# Enable CORS for local web interfaces and mobile app bridge
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize shared RAG pipeline instance
pipeline = ChatbotRAGPipeline(settings=settings)
chat_repo = ChatRepository()


@app.on_event("startup")
def _startup() -> None:
    init_langfuse()


@app.on_event("shutdown")
def _shutdown() -> None:
    tracing_flush()


@app.get("/health")
async def health_check() -> dict[str, str]:
    """Health check endpoint providing runtime provider info."""
    return {
        "status": "healthy",
        "llm_provider": settings.llm_provider,
        "deepseek_model": settings.deepseek_model,
        "nim_model": settings.nim_model_agent,
    }


@app.post("/api/chat/stream")
async def chat_stream_endpoint(request: ChatbotQueryRequest) -> StreamingResponse:
    """Stream response tokens token-by-token in real-time via Server-Sent Events (SSE).

    Each event chunk is formatted as:
      data: {"type": "token", "token": "..."}

    When complete, the final response with citations and suggested actions is sent:
      data: {"type": "done", "response": {...}}
      data: [DONE]
    """
    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            async for chunk in pipeline.answer_query_stream(request):
                if chunk.type == ChatbotStreamChunkType.TOKEN:
                    payload = json.dumps(
                        {"type": "token", "token": chunk.token},
                        ensure_ascii=False,
                    )
                    yield f"data: {payload}\n\n"
                elif chunk.type == ChatbotStreamChunkType.DONE:
                    resp_dict = (
                        chunk.response.model_dump(mode="json")
                        if chunk.response
                        else {}
                    )
                    payload = json.dumps(
                        {"type": "done", "response": resp_dict},
                        ensure_ascii=False,
                    )
                    yield f"data: {payload}\n\n"

            yield "data: [DONE]\n\n"

        except Exception as exc:
            logger.error("Error in streaming chat endpoint: %s", exc, exc_info=True)
            err_payload = json.dumps(
                {"type": "error", "error": str(exc)},
                ensure_ascii=False,
            )
            yield f"data: {err_payload}\n\n"
            yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chat", response_model=ChatbotResponse)
async def chat_endpoint(request: ChatbotQueryRequest) -> ChatbotResponse:
    """Non-streaming Q&A endpoint returning the complete grounded response."""
    try:
        response = await pipeline.answer_query(request)
        return response
    except Exception as exc:
        logger.error("Error in chat endpoint: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=str(exc))




@app.get("/api/chat/sessions/{session_id}/history", response_model=ChatSessionHistoryResponse)
async def get_session_history(session_id: str) -> ChatSessionHistoryResponse:
    """Retrieve full conversation history for a given chat session."""
    sess = chat_repo.get_session(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    messages = chat_repo.get_session_messages(session_id, limit=100)
    chat_messages = [
        ChatMessage(
            role=MessageRole(m["role"]),
            content=m["content"],
        )
        for m in messages
    ]
    return ChatSessionHistoryResponse(
        session_id=session_id,
        driver_ref=sess.driver_ref,
        case_id=sess.case_id,
        messages=chat_messages,
        total_messages=len(chat_messages),
    )


@app.delete("/api/chat/sessions/{session_id}")
async def delete_session(session_id: str) -> dict[str, str]:
    """Delete a chat session and its complete message history."""
    deleted = chat_repo.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session {session_id} not found")
    return {"status": "deleted", "session_id": session_id}


@app.get("/api/chat/drivers/{driver_ref}/sessions", response_model=list[dict[str, Any]])
async def list_driver_sessions(driver_ref: str) -> list[dict[str, Any]]:
    """List recent chat sessions for a specific driver."""
    return chat_repo.list_driver_sessions(driver_ref)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "backend.api:app",
        host=settings.backend_host,
        port=settings.backend_port,
        reload=False,
    )
