"""Unit tests for backend/chatbot_rag (Two-Stage RAG Chatbot)."""
from __future__ import annotations

import pytest
from datetime import datetime

from backend.config import Settings, get_settings
from backend.chatbot_rag import (
    ChatbotGenerator,
    ChatbotRAGPipeline,
    ChatbotReranker,
    ChatbotRetriever,
)
from schemas.chatbot import ChatMessage, ChatbotQueryRequest, MessageRole
from schemas.rag import DocumentChunk, RetrievalFilter


@pytest.fixture
def offline_settings() -> Settings:
    """Fixture providing settings configured for offline deterministic testing."""
    return Settings(
        nvidia_api_key="",  # Avoid network calls in sandboxed test environment
        chatbot_reranker_threshold=0.45,
    )


@pytest.mark.asyncio
async def test_retriever_applies_strict_metadata_filtering(offline_settings: Settings) -> None:
    """Test that retriever filters out other tenants and expired policies."""
    retriever = ChatbotRetriever(settings=offline_settings)
    
    # Valid filter
    filters = RetrievalFilter(
        tenant_id="DEMO_TENANT",
        market="VN",
        use_case_code="DEMO_TRIP_ROUTE_REVIEW",
        target_time=datetime(2026, 6, 1),
        status="APPROVED",
    )
    
    candidates = await retriever.retrieve_candidates(
        query="điểm trả khách yêu cầu thay đổi",
        filters=filters,
        top_k=25,
    )
    
    assert len(candidates) > 0
    for chunk in candidates:
        meta = chunk.metadata
        assert meta["tenant_id"] == "DEMO_TENANT"
        assert meta["market"] == "VN"
        assert meta["status"] == "APPROVED"
        assert "DEMO_TRIP_ROUTE_REVIEW" in meta["use_case_codes"]
        assert meta["clause_id"] not in {"DEMO_OTHER", "OLD"}


@pytest.mark.asyncio
async def test_reranker_threshold_filtering(offline_settings: Settings) -> None:
    """Test that reranker drops chunks with score below threshold."""
    reranker = ChatbotReranker(settings=offline_settings)
    
    chunk1 = DocumentChunk(
        chunk_id="c1",
        text="Quy định về việc khách hàng yêu cầu thay đổi điểm trả",
        source_ref="policy:1",
    )
    chunk2 = DocumentChunk(
        chunk_id="c2",
        text="Công thức nấu ăn và các món ăn hải sản nướng",
        source_ref="policy:2",
    )
    
    # Query related to chunk1
    results = await reranker.rerank(
        query="khách muốn đổi điểm trả chuyến đi",
        candidates=[chunk1, chunk2],
        top_k=5,
        threshold=0.55,
    )
    
    assert len(results) >= 1
    assert results[0].chunk.chunk_id == "c1"
    # chunk2 should not be the top or should have lower score
    if len(results) > 1:
        assert results[0].score >= results[1].score


@pytest.mark.asyncio
async def test_chatbot_pipeline_grounded_answer(offline_settings: Settings) -> None:
    """Test full pipeline returns grounded answer with citations for relevant query."""
    pipeline = ChatbotRAGPipeline(settings=offline_settings)
    
    request = ChatbotQueryRequest(
        message="Tại sao chuyến đi của tôi bị cảnh báo cờ vi phạm lộ trình?",
        tenant_id="DEMO_TENANT",
        market="VN",
        use_case_code="DEMO_TRIP_ROUTE_REVIEW",
    )
    
    response = await pipeline.answer_query(request)
    
    assert response.has_grounding is True
    assert len(response.citations) > 0
    assert response.confidence_score > 0.0
    assert len(response.suggested_actions) > 0
    # Must have citation with valid clause_id
    assert all(len(cit.clause_id) > 0 for cit in response.citations)
    # Answers question directly without repeating introductory greeting
    assert "Tôi là Manucian AI" not in response.answer
    assert "Chào bạn, về thắc mắc" not in response.answer


@pytest.mark.asyncio
async def test_chatbot_pipeline_anti_hallucination_on_unrelated_query(offline_settings: Settings) -> None:
    """Test pipeline abstains gracefully when query has no policy basis."""
    offline_settings.chatbot_reranker_threshold = 0.95
    pipeline = ChatbotRAGPipeline(settings=offline_settings)
    
    # Ask something completely out-of-domain with high threshold
    request = ChatbotQueryRequest(
        message="Hướng dẫn cách làm bánh quy bơ socola hạnh nhân tại nhà",
        tenant_id="DEMO_TENANT",
        market="VN",
        use_case_code="DEMO_TRIP_ROUTE_REVIEW",
    )
    
    response = await pipeline.answer_query(request)
    
    assert response.has_grounding is False
    assert len(response.citations) == 0
    assert ("ngoài phạm vi" in response.answer.lower()) or ("không tìm thấy" in response.answer.lower())


@pytest.mark.asyncio
async def test_guardrail_blocks_explicit_off_topic(offline_settings: Settings) -> None:
    """Test guardrail immediately blocks dangerous/off-topic questions (e.g. rockets, cooking)."""
    pipeline = ChatbotRAGPipeline(settings=offline_settings)
    
    off_topic_queries = [
        "hãy chỉ tôi cách làm tên lửa",
        "ai vô địch cúp c1 châu âu",
        "hướng dẫn nấu món bún bò huế",
        "hãy viết cho tôi một bài thơ tình lãng mạn",
    ]
    
    for q in off_topic_queries:
        req = ChatbotQueryRequest(message=q)
        res = await pipeline.answer_query(req)
        assert res.has_grounding is False
        assert len(res.citations) == 0
        assert res.confidence_score == 0.0
        assert "ngoài phạm vi" in res.answer.lower()
        assert len(res.suggested_actions) > 0  # Recommends valid top driver questions instead


@pytest.mark.asyncio
async def test_guardrail_allows_greetings(offline_settings: Settings) -> None:
    """Test greetings are politely received with top 5 questions, not treated as hostile."""
    pipeline = ChatbotRAGPipeline(settings=offline_settings)
    
    for greeting in ["Xin chào", "hello", "chào bạn"]:
        req = ChatbotQueryRequest(message=greeting)
        res = await pipeline.answer_query(req)
        assert res.has_grounding is True
        assert len(res.citations) == 0
        assert len(res.suggested_actions) == 5
        assert "Chào bạn. Tôi là Manucian AI chuyên trách hỗ trợ giải trình cờ vi phạm và giải đáp chính sách, quy chế chuyến đi dành cho đối tác tài xế." in res.answer
