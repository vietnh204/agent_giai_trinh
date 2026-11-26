"""Unit tests for DeepSeek to NVIDIA NIM model fallback mechanism.

Validates that when DeepSeek is not configured or encounters errors (HTTP error,
network exception, empty content), the system automatically fails over to the
NVIDIA NIM model for both generation and decomposition.
"""
from __future__ import annotations

import httpx
import pytest
import respx

from backend.config import Settings
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.decomposer import QueryDecomposer
from schemas.rag import DocumentChunk, ScoredChunk


@pytest.fixture
def base_settings() -> Settings:
    """Fixture providing base settings for fallback tests."""
    return Settings(
        llm_provider="deepseek",
        deepseek_api_key="test-deepseek-key",
        deepseek_base_url="https://api.deepseek.com",
        deepseek_model="deepseek-chat",
        nvidia_api_key="test-nvidia-key",
        nvidia_base_url="https://integrate.api.nvidia.com",
        nim_model_agent="nvidia/nemotron-3.5-super-vl-120b-a12b",
        nim_model_decomposer="z-ai/glm-5.3-flash",
    )


@pytest.fixture
def sample_chunk() -> ScoredChunk:
    chunk = DocumentChunk(
        chunk_id="chunk-1",
        text="Tài xế phải thông báo sự cố ngay khi phát sinh.",
        source_ref="policy:DEMO:v1:01",
        metadata={"clause_id": "SEC_01", "policy_id": "DEMO_POL"},
    )
    return ScoredChunk(chunk=chunk, score=0.95)


# =========================================================================
# 1. Generator Tests
# =========================================================================

@pytest.mark.asyncio
@respx.mock
async def test_generator_calls_deepseek_when_normal(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When DeepSeek is healthy, it should be called directly."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=200,
        json={
            "model": "deepseek-chat",
            "choices": [{"message": {"content": "DeepSeek normal response ([SEC_01] thuộc DEMO_POL)"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        },
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={"choices": [{"message": {"content": "NIM response"}}]},
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert ds_route.called
    assert not nim_route.called
    assert "DeepSeek normal response" in answer
    assert model_used == "deepseek-chat"


@pytest.mark.asyncio
@respx.mock
async def test_generator_fallback_to_nim_when_deepseek_key_missing(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When deepseek_api_key is empty/missing, immediately switch to NVIDIA NIM."""
    base_settings.deepseek_api_key = ""

    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(status_code=200)
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "choices": [{"message": {"content": "NIM response for missing DeepSeek key"}}],
            "usage": {"prompt_tokens": 15, "completion_tokens": 25, "total_tokens": 40},
        },
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert not ds_route.called
    assert nim_route.called
    assert "NIM response for missing DeepSeek key" in answer
    assert model_used == "nvidia/nemotron-3.5-super-vl-120b-a12b"


@pytest.mark.asyncio
@respx.mock
async def test_generator_fallback_to_nim_when_deepseek_http_error(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When DeepSeek returns HTTP 500 / 503 / 404, fallback to NVIDIA NIM."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=500,
        text="Internal Server Error from DeepSeek",
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "choices": [{"message": {"content": "NIM response after DeepSeek 500 error"}}],
        },
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert ds_route.called
    assert nim_route.called
    assert "NIM response after DeepSeek 500 error" in answer
    assert model_used == "nvidia/nemotron-3.5-super-vl-120b-a12b"


@pytest.mark.asyncio
@respx.mock
async def test_generator_fallback_to_nim_when_deepseek_network_exception(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When DeepSeek raises network connection / timeout exception, fallback to NIM."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").mock(
        side_effect=httpx.ConnectError("Failed to resolve api.deepseek.com")
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "choices": [{"message": {"content": "NIM response after network exception"}}],
        },
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert ds_route.called
    assert nim_route.called
    assert "NIM response after network exception" in answer
    assert model_used == "nvidia/nemotron-3.5-super-vl-120b-a12b"


@pytest.mark.asyncio
@respx.mock
async def test_generator_fallback_to_nim_when_deepseek_empty_content(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When DeepSeek returns status 200 but empty choices or empty content, fallback to NIM."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=200,
        json={"choices": [{"message": {"content": ""}}]},
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "choices": [{"message": {"content": "NIM response after empty content"}}],
        },
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert ds_route.called
    assert nim_route.called
    assert "NIM response after empty content" in answer
    assert model_used == "nvidia/nemotron-3.5-super-vl-120b-a12b"


@pytest.mark.asyncio
@respx.mock
async def test_generator_fallback_to_local_when_both_fail(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When both DeepSeek and NVIDIA NIM fail, return deterministic grounded answer."""
    respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=500,
        text="DeepSeek down",
    )
    respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=503,
        text="NIM service unavailable",
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert model_used == "local_fallback"
    assert "Tài xế phải thông báo" in answer
    assert "Lưu ý" in answer
    assert "[SEC_01]" in answer


# =========================================================================
# 2. Decomposer Tests
# =========================================================================

@pytest.mark.asyncio
@respx.mock
async def test_decomposer_fallback_to_nim_when_deepseek_key_missing(
    base_settings: Settings,
) -> None:
    """Decomposer switches to NIM when deepseek_api_key is missing."""
    base_settings.deepseek_api_key = ""

    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(status_code=200)
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "choices": [{
                "message": {
                    "content": '["Xe bị hỏng cần nộp giấy tờ gì?", "Thời gian lưu kho tối đa bao lâu?"]'
                }
            }],
        },
    )

    decomposer = QueryDecomposer(settings=base_settings)
    sub_queries = await decomposer._decompose_with_llm(
        "Xe bị hỏng cần nộp giấy tờ gì và thời gian lưu kho tối đa bao lâu?"
    )

    assert not ds_route.called
    assert nim_route.called
    assert len(sub_queries) == 2
    assert "Xe bị hỏng" in sub_queries[0]
    assert "lưu kho" in sub_queries[1]


@pytest.mark.asyncio
@respx.mock
async def test_decomposer_fallback_to_nim_when_deepseek_errors(
    base_settings: Settings,
) -> None:
    """Decomposer falls back to NIM when DeepSeek returns error code or raises exception."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=502,
        text="Bad Gateway from DeepSeek",
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "choices": [{
                "message": {
                    "content": '["Câu hỏi 1 sau lỗi 502?", "Câu hỏi 2 sau lỗi 502?"]'
                }
            }],
        },
    )

    decomposer = QueryDecomposer(settings=base_settings)
    sub_queries = await decomposer._decompose_with_llm(
        "Xe bị hỏng cần nộp giấy tờ gì và thời gian lưu kho tối đa bao lâu?"
    )

    assert ds_route.called
    assert nim_route.called
    assert len(sub_queries) == 2
    assert "Câu hỏi 1 sau lỗi 502?" in sub_queries[0]


@pytest.mark.asyncio
@respx.mock
async def test_generator_fallback_to_nim_when_deepseek_429_rate_limit(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """When DeepSeek returns HTTP 429 (Rate Limit / Too Many Requests), immediately fallback to NIM."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=429,
        text="Rate limit exceeded: Too Many Requests",
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "model": "nvidia/nemotron-3.5-super-vl-120b-a12b",
            "choices": [{"message": {"content": "NIM response triggered immediately by 429 rate limit"}}],
        },
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, model_used = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert ds_route.called
    assert nim_route.called
    assert "NIM response triggered immediately by 429 rate limit" in answer
    assert model_used == "nvidia/nemotron-3.5-super-vl-120b-a12b"


@pytest.mark.asyncio
@respx.mock
async def test_decomposer_fallback_to_nim_when_deepseek_429_rate_limit(
    base_settings: Settings,
) -> None:
    """When DeepSeek decomposer hits HTTP 429, immediately fallback to NIM decomposer."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=429,
        text="Rate limit exceeded",
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={
            "choices": [{
                "message": {
                    "content": '["Câu hỏi 1 sau 429 rate limit?", "Câu hỏi 2 sau 429 rate limit?"]'
                }
            }],
        },
    )

    decomposer = QueryDecomposer(settings=base_settings)
    sub_queries = await decomposer._decompose_with_llm(
        "Xe bị hỏng cần nộp giấy tờ gì và thời gian lưu kho tối đa bao lâu?"
    )

    assert ds_route.called
    assert nim_route.called
    assert len(sub_queries) == 2
    assert "sau 429 rate limit" in sub_queries[0]


def test_immediate_fallback_status_codes_contains_429() -> None:
    """Ensure HTTP 429 is present in the immediate fallback status code set."""
    from backend.chatbot_rag.llm_common import IMMEDIATE_FALLBACK_HTTP_STATUS_CODES
    from backend.config import get_settings

    assert 429 in IMMEDIATE_FALLBACK_HTTP_STATUS_CODES
    assert 429 in get_settings().llm_fallback_status_codes


@pytest.mark.asyncio
@respx.mock
async def test_ssl_verify_failure_falls_back_without_insecure_retry(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """An SSL verify failure must never be retried with verify=False (that would leak the API key); fall back to the next provider."""
    ds_route = respx.post("https://api.deepseek.com/chat/completions")
    ds_route.side_effect = httpx.ConnectError(
        "[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1018)"
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        json={"model": "nim", "choices": [{"message": {"content": "Answer from NIM ([SEC_01] thuộc DEMO_POL)"}}]},
    )

    generator = ChatbotGenerator(settings=base_settings)
    answer, _ = await generator._call_llm(
        query="Xe bị hỏng",
        context="Căn cứ quy định",
        scored_chunks=[sample_chunk],
    )

    assert ds_route.call_count == 1
    assert nim_route.called
    assert "Answer from NIM" in answer


# =========================================================================
# 3. Streaming & Fallback Tests
# =========================================================================

@pytest.mark.asyncio
@respx.mock
async def test_stream_chat_with_fallback_normal(base_settings: Settings) -> None:
    """When DeepSeek is healthy, streaming should yield tokens as they arrive."""
    from backend.chatbot_rag.llm_common import stream_chat_with_fallback

    sse_body = (
        'data: {"choices": [{"delta": {"content": "Chào"}}]}\n\n'
        'data: {"choices": [{"delta": {"content": " bạn"}}]}\n\n'
        'data: {"choices": [{"delta": {"content": " tài xế"}}]}\n\n'
        'data: [DONE]\n\n'
    )
    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=200,
        content=sse_body,
        headers={"content-type": "text/event-stream"},
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        content='data: {"choices": [{"delta": {"content": "NIM"}}]}\n\ndata: [DONE]\n\n',
        headers={"content-type": "text/event-stream"},
    )

    tokens = []
    async for token in stream_chat_with_fallback(
        messages=[{"role": "user", "content": "Xin chào"}],
        settings=base_settings,
        nim_model="nvidia/nemotron-3.5-super-vl-120b-a12b",
        deepseek_model="deepseek-chat",
    ):
        tokens.append(token)

    assert ds_route.called
    assert not nim_route.called
    assert tokens == ["Chào", " bạn", " tài xế"]


@pytest.mark.asyncio
@respx.mock
async def test_stream_chat_with_fallback_flushes_langfuse(base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    """Streaming must flush the Langfuse batch when the stream ends (flush runs in a background thread)."""
    import threading

    from backend.chatbot_rag import llm_common

    flushed = threading.Event()

    class _FakeGen:
        def update(self, **kw): pass
        def end(self): pass

    class _FakeClient:
        def start_observation(self, **kw): return _FakeGen()
        def flush(self): flushed.set()

    monkeypatch.setattr(llm_common, "get_client", lambda: _FakeClient())
    respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=200,
        content='data: {"choices": [{"delta": {"content": "Hi"}}]}\n\ndata: [DONE]\n\n',
        headers={"content-type": "text/event-stream"},
    )

    async for _ in llm_common.stream_chat_with_fallback(
        messages=[{"role": "user", "content": "Xin chào"}],
        settings=base_settings,
        nim_model="nvidia/nemotron-3.5-super-vl-120b-a12b",
        deepseek_model="deepseek-chat",
    ):
        pass

    assert flushed.wait(timeout=2), "Langfuse flush was not called after stream ended"


@pytest.mark.asyncio
@respx.mock
async def test_stream_chat_with_fallback_failover_on_429(base_settings: Settings) -> None:
    """When DeepSeek returns HTTP 429 on stream start, auto fallback to NVIDIA NIM stream."""
    from backend.chatbot_rag.llm_common import stream_chat_with_fallback

    ds_route = respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=429,
        text="Rate limit exceeded",
    )
    nim_sse = (
        'data: {"choices": [{"delta": {"content": "NIM"}}]}\n\n'
        'data: {"choices": [{"delta": {"content": " stream"}}]}\n\n'
        'data: {"choices": [{"delta": {"content": " token"}}]}\n\n'
        'data: [DONE]\n\n'
    )
    nim_route = respx.post("https://integrate.api.nvidia.com/v1/chat/completions").respond(
        status_code=200,
        content=nim_sse,
        headers={"content-type": "text/event-stream"},
    )

    tokens = []
    async for token in stream_chat_with_fallback(
        messages=[{"role": "user", "content": "Hồ sơ vi phạm"}],
        settings=base_settings,
        nim_model="nvidia/nemotron-3.5-super-vl-120b-a12b",
        deepseek_model="deepseek-chat",
    ):
        tokens.append(token)

    assert ds_route.called
    assert nim_route.called
    assert tokens == ["NIM", " stream", " token"]


@pytest.mark.asyncio
@respx.mock
async def test_generator_generate_response_stream(
    base_settings: Settings,
    sample_chunk: ScoredChunk,
) -> None:
    """Test generator.generate_response_stream yields token chunks followed by final done response."""
    from schemas.chatbot import ChatbotStreamChunkType

    sse_body = (
        'data: {"choices": [{"delta": {"content": "Căn cứ quy định ([SEC_01] thuộc DEMO_POL)"}}]}\n\n'
        'data: {"choices": [{"delta": {"content": " bạn cần nộp biên bản."}}]}\n\n'
        'data: [DONE]\n\n'
    )
    respx.post("https://api.deepseek.com/chat/completions").respond(
        status_code=200,
        content=sse_body,
        headers={"content-type": "text/event-stream"},
    )

    generator = ChatbotGenerator(settings=base_settings)
    generator.langfuse = None  # Disable Langfuse cloud calls in unit test

    tokens = []
    final_chunk = None

    async for chunk in generator.generate_response_stream(
        query="Xe bị hỏng cần nộp gì?",
        scored_chunks=[sample_chunk],
    ):
        if chunk.type == ChatbotStreamChunkType.TOKEN:
            tokens.append(chunk.token)
        elif chunk.type == ChatbotStreamChunkType.DONE:
            final_chunk = chunk

    assert len(tokens) >= 2
    assert final_chunk is not None
    assert final_chunk.response is not None
    assert "Căn cứ quy định" in final_chunk.response.answer
    assert len(final_chunk.citations) > 0
    assert final_chunk.has_grounding is True
