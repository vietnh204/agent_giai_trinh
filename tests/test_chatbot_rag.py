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
        deepseek_api_key="",  # Avoid network calls in sandboxed test environment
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
    
    for greeting in ["Xin chào", "hello", "chào bạn", "chào bạn ơi", "alo ad", "chào admin", "alo bạn ơi"]:
        req = ChatbotQueryRequest(message=greeting)
        res = await pipeline.answer_query(req)
        assert res.has_grounding is True
        assert len(res.citations) == 0
        assert len(res.suggested_actions) == 5
        assert "Chào bạn. Tôi là Manucian AI chuyên trách hỗ trợ giải trình cờ vi phạm và giải đáp chính sách, quy chế chuyến đi dành cho đối tác tài xế." in res.answer


def test_is_acknowledgement_matches_only_bare_reactions() -> None:
    from backend.chatbot_rag.pipeline import is_acknowledgement

    for msg in ["thế à", "Thế à?", "ok", "vậy hả?", "ừ", "hiểu rồi ạ"]:
        assert is_acknowledgement(msg), msg
    # Có nội dung nghiệp vụ phía sau thì là câu hỏi thật, không được bypass
    for msg in ["thế à bao lâu phải gửi giải trình", "", "à", "cho hỏi quy định chia ca"]:
        assert not is_acknowledgement(msg), msg


@pytest.mark.asyncio
async def test_acknowledgement_skips_retrieval(offline_settings: Settings) -> None:
    """'thế à' là phản hồi xác nhận: trả lời ngắn, không retrieval, không trích điều khoản."""
    from backend.chatbot_rag.pipeline import ACK_REPLY

    pipeline = ChatbotRAGPipeline(settings=offline_settings)

    async def _no_retrieval(**_: object) -> list:
        raise AssertionError("retrieval must not run for acknowledgements")

    pipeline.retriever.retrieve_candidates = _no_retrieval  # type: ignore[method-assign]

    res = await pipeline.answer_query(ChatbotQueryRequest(message="thế à"))
    assert res.answer == ACK_REPLY
    assert res.citations == []
    assert res.has_grounding is False


@pytest.mark.asyncio
async def test_query_decomposition_atomic_query(offline_settings: Settings) -> None:
    """Test that atomic single-intent query is preserved without unnecessary split."""
    from backend.chatbot_rag.decomposer import QueryDecomposer
    decomposer = QueryDecomposer(settings=offline_settings)
    
    q = "Xe tôi bị hỏng trên đường thì cần giấy tờ gì để giải trình?"
    sub_queries = await decomposer.decompose(q)
    assert len(sub_queries) == 1
    assert sub_queries[0] == q


@pytest.mark.asyncio
async def test_query_decomposition_compound_query(offline_settings: Settings) -> None:
    """Test that compound query with multiple questions is correctly separated."""
    from backend.chatbot_rag.decomposer import QueryDecomposer
    decomposer = QueryDecomposer(settings=offline_settings)
    
    q = "Xe tôi bị hỏng trên đường thì cần nộp giấy tờ gì, và thời gian lưu kho ghép kho tối đa là bao lâu?"
    sub_queries = await decomposer.decompose(q)
    assert len(sub_queries) == 2
    assert any("hỏng" in sq.lower() for sq in sub_queries)
    assert any("kho" in sq.lower() for sq in sub_queries)


@pytest.mark.asyncio
async def test_pipeline_multi_retrieval_and_stitched_chunks(offline_settings: Settings) -> None:
    """Test pipeline performs multi-retrieval and pooled reranking for compound queries."""
    pipeline = ChatbotRAGPipeline(settings=offline_settings)
    
    compound_query = (
        "Xe tôi bị hỏng trên đường thì cần giấy tờ gì để giải trình, "
        "và tài xế ghép kho ngoài khu vực quy định thì bị chế tài như thế nào?"
    )
    req = ChatbotQueryRequest(
        message=compound_query,
        tenant_id="DEMO_TENANT",
        market="VN",
        use_case_code="DEMO_TRIP_ROUTE_REVIEW",
    )
    res = await pipeline.answer_query(req)
    
    assert res.has_grounding is True
    assert len(res.citations) >= 2
    # Check that stitched citations include both breakdown and depot policies
    clause_ids = [c.clause_id.upper() for c in res.citations]
    has_breakdown = any("BREAKDOWN" in cid or "EMERGENCY" in cid or "EVID" in cid for cid in clause_ids)
    has_depot = any("DEPOT" in cid for cid in clause_ids)
    assert has_breakdown, f"Expected breakdown policy in citations, got: {clause_ids}"
    assert has_depot, f"Expected depot policy in citations, got: {clause_ids}"

    # Verify driver-facing UX format requirements:
    # 1. Section structure: "1." and "2."
    assert "1." in res.answer
    assert "2." in res.answer
    # 2. End-of-clause citation in parentheses: "([CLAUSE] thuộc POLICY)"
    assert "thuộc" in res.answer and "(" in res.answer and ")" in res.answer
    # 3. Clean output: no technical metrics
    assert "Điểm tin cậy" not in res.answer
    assert "Grounded" not in res.answer
    assert "confidence" not in res.answer.lower()
    # 4. Integrated guidance/notes
    assert "Lưu ý" in res.answer


def test_deduplication_merges_similar_chunks_and_groups_citations() -> None:
    """Test deduplicator merges chunks with >85% text similarity and groups their citations."""
    from backend.chatbot_rag.deduplicator import deduplicate_chunks
    from schemas.rag import DocumentChunk, ScoredChunk

    chunk1 = DocumentChunk(
        chunk_id="c1",
        text="Tài xế không được tự ý ghép kho ngoài khu vực được chỉ định mà không có chỉ thị điều phối.",
        metadata={"clause_id": "DEPOT_02", "policy_id": "DEMO_POLICY_02"},
        source_ref="policy:DEMO_POLICY_02:v1.0:DEPOT_02",
    )
    sc1 = ScoredChunk(chunk=chunk1, score=0.989)

    chunk2 = DocumentChunk(
        chunk_id="c2",
        text="Tài xế không được tự ý ghép kho ngoài khu vực được chỉ định mà không có chỉ thị điều phối.",
        metadata={"clause_id": "DEPOT_05", "policy_id": "DEMO_POLICY_21"},
        source_ref="policy:DEMO_POLICY_21:v1.0:DEPOT_05",
    )
    sc2 = ScoredChunk(chunk=chunk2, score=0.991)

    chunk3 = DocumentChunk(
        chunk_id="c3",
        text="Hư hỏng xe phải được báo ngay cho bộ điều phối và có bản ghi sự cố hoặc gọi cứu hộ.",
        metadata={"clause_id": "BREAKDOWN_01", "policy_id": "DEMO_POLICY_11"},
        source_ref="policy:DEMO_POLICY_11:v1.0:BREAKDOWN_01",
    )
    sc3 = ScoredChunk(chunk=chunk3, score=0.956)

    deduped = deduplicate_chunks([sc1, sc2, sc3], threshold=0.85)

    # 3 chunks should be reduced to 2 (DEPOT_02 and DEPOT_05 merged)
    assert len(deduped) == 2
    # The survivor between DEMO_POLICY_02 and DEMO_POLICY_21 should be DEMO_POLICY_21 (newer policy)
    depot_chunk = next(sc for sc in deduped if "DEPOT" in sc.chunk.metadata["clause_id"])
    assert depot_chunk.chunk.metadata["clause_id"] == "DEPOT_05"
    # Check grouped citation tag
    tag = depot_chunk.chunk.metadata.get("citation_tag", "")
    assert "[DEPOT_05] thuộc DEMO_POLICY_21" in tag
    assert "[DEPOT_02] thuộc DEMO_POLICY_02" in tag
    assert tag.startswith("(") and tag.endswith(")")


def test_cosine_similarity_computation() -> None:
    """Test pure cosine similarity calculations on distinct vector scenarios."""
    from backend.chatbot_rag.embedding import compute_cosine_similarity

    # 1. Identical vectors -> 1.0
    v1 = [1.0, 2.0, 3.0]
    assert pytest.approx(compute_cosine_similarity(v1, v1), 0.001) == 1.0

    # 2. Orthogonal vectors -> 0.0
    v2 = [1.0, 0.0, 0.0]
    v3 = [0.0, 1.0, 0.0]
    assert pytest.approx(compute_cosine_similarity(v2, v3), 0.001) == 0.0

    # 3. Opposite vectors -> -1.0
    v4 = [-1.0, -2.0, -3.0]
    assert pytest.approx(compute_cosine_similarity(v1, v4), 0.001) == -1.0

    # 4. Zero / empty vectors -> 0.0
    assert compute_cosine_similarity([], v1) == 0.0
    assert compute_cosine_similarity([0.0, 0.0], [0.0, 0.0]) == 0.0


def test_subquery_filtering_duplicate_context(offline_settings: Settings) -> None:
    """Test that sub-queries with duplicate context (>0.82 similarity) are deduplicated."""
    from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter

    adapter = ChatbotEmbeddingAdapter(settings=offline_settings)

    # Two questions with virtually identical context/intent
    sub_queries = [
        "Xe tôi bị hỏng trên đường thì cần giấy tờ gì để giải trình?",
        "Xe tôi bị hỏng trên đường cần nộp giấy tờ gì để giải trình?",
    ]

    filtered = adapter.filter_sub_queries(
        sub_queries=sub_queries,
        original_query="Xe bị hỏng",
        duplicate_threshold=0.82,
    )

    # Duplicate context should be eliminated, retaining only 1 sub-query
    assert len(filtered) == 1
    assert "hỏng" in filtered[0].lower()


def test_subquery_filtering_semantic_paraphrases(offline_settings: Settings) -> None:
    """Test semantic equivalence deduplication when sub-queries use completely different synonyms."""
    from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter

    adapter = ChatbotEmbeddingAdapter(settings=offline_settings)

    # Case 1: User's real test case - expense reimbursement deadline phrased in 2 different ways
    expense_sub_queries = [
        "Thời hạn nộp hồ sơ thanh toán công tác phí là bao lâu?",
        "Đi công tác về thì trong mấy ngày phải nộp lại hóa đơn?",
    ]
    filtered_expense = adapter.filter_sub_queries(
        sub_queries=expense_sub_queries,
        original_query="Hạn nộp hồ sơ công tác phí và đi công tác về mấy ngày nộp hóa đơn",
    )
    assert len(filtered_expense) == 1, f"Expected 1 sub-query, got: {filtered_expense}"

    # Case 2: Penalty for depot violation phrased differently
    depot_sub_queries = [
        "Mức phạt khi tự ý ghép kho là bao nhiêu?",
        "Tài xế tự ý ghép kho ngoài khu vực quy định bị trừ bao nhiêu tiền?",
    ]
    filtered_depot = adapter.filter_sub_queries(
        sub_queries=depot_sub_queries,
        original_query="Mức phạt tự ý ghép kho",
    )
    assert len(filtered_depot) == 1, f"Expected 1 sub-query, got: {filtered_depot}"

    # Case 3: Appeal submission deadline phrased differently
    appeal_sub_queries = [
        "Thời hạn nộp giải trình là mấy ngày?",
        "Trong vòng bao lâu thì phải gửi đơn khiếu nại cờ vi phạm?",
    ]
    filtered_appeal = adapter.filter_sub_queries(
        sub_queries=appeal_sub_queries,
        original_query="Thời hạn gửi giải trình",
    )
    assert len(filtered_appeal) == 1, f"Expected 1 sub-query, got: {filtered_appeal}"


def test_subquery_filtering_spam_and_off_topic(offline_settings: Settings) -> None:
    """Test that spam and off-topic hallucinated sub-queries are filtered out."""
    from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter

    adapter = ChatbotEmbeddingAdapter(settings=offline_settings)

    sub_queries = [
        "Xe tôi bị hỏng trên đường thì cần giấy tờ gì để giải trình?",
        "Hướng dẫn cách nấu món bún bò huế thơm ngon tại nhà",
        "Vay tiền nhanh online lãi suất 0 đồng giải ngân ngay",
    ]

    filtered = adapter.filter_sub_queries(
        sub_queries=sub_queries,
        original_query="Xe hỏng trên đường cần giải trình gì?",
        spam_threshold=0.15,
    )

    # Spam / off-topic queries must be dropped
    assert len(filtered) == 1
    assert "hỏng" in filtered[0].lower()
    assert not any("bún bò" in sq.lower() for sq in filtered)
    assert not any("vay tiền" in sq.lower() for sq in filtered)


def test_subquery_filtering_keeps_distinct_compound_intents(offline_settings: Settings) -> None:
    """Test that legitimately distinct sub-questions are both retained."""
    from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter

    adapter = ChatbotEmbeddingAdapter(settings=offline_settings)

    sub_queries = [
        "Xe tôi bị hỏng trên đường thì cần giấy tờ gì để giải trình?",
        "Tài xế tự ý ghép kho ngoài khu vực quy định bị xử phạt thế nào?",
    ]

    filtered = adapter.filter_sub_queries(
        sub_queries=sub_queries,
        original_query="Xe hỏng cần giấy tờ gì và ghép kho bị phạt thế nào?",
        duplicate_threshold=0.82,
        spam_threshold=0.15,
    )

    # Both distinct intents must be kept
    assert len(filtered) == 2
    assert any("hỏng" in sq.lower() for sq in filtered)
    assert any("ghép kho" in sq.lower() for sq in filtered)


@pytest.mark.asyncio
async def test_decomposer_applies_cosine_filtering_automatically(offline_settings: Settings) -> None:
    """Test that QueryDecomposer automatically applies cosine similarity filter."""
    from backend.chatbot_rag.decomposer import QueryDecomposer

    decomposer = QueryDecomposer(settings=offline_settings)

    # Decompose compound query
    query = "Xe tôi bị hỏng trên đường thì cần nộp giấy tờ gì, và ghép kho ngoài khu vực thì bị phạt thế nào?"
    sub_queries = await decomposer.decompose(query)

    assert len(sub_queries) == 2
    assert any("hỏng" in sq.lower() for sq in sub_queries)
    assert any("ghép kho" in sq.lower() for sq in sub_queries)


def test_chat_message_timestamp_utc_aware() -> None:
    """Test ChatMessage timestamp is timezone-aware UTC datetime (Issue 11)."""
    from datetime import timezone
    msg = ChatMessage(role=MessageRole.USER, content="Hello")
    assert msg.timestamp.tzinfo is not None
    assert msg.timestamp.tzinfo == timezone.utc


def test_text_similarity_length_prefilter_and_performance() -> None:
    """Test compute_text_similarity handles length discrepancies and evaluates quickly (Issue 10)."""
    from backend.chatbot_rag.deduplicator import compute_text_similarity
    # Huge length difference should immediately return 0.0 without slow SequenceMatcher
    short_text = "Xe hỏng"
    long_text = "Tài xế phải thông báo sự cố ngay khi phát sinh và gửi các tài liệu minh chứng lên hệ thống để đối soát " * 10
    sim = compute_text_similarity(short_text, long_text)
    assert sim == 0.0

    # Near identical text should have high similarity
    t1 = "Tài xế không được tự ý ghép kho ngoài khu vực quy định"
    t2 = "Tài xế không được tự ý ghép kho ngoài khu vực được quy định"
    assert compute_text_similarity(t1, t2) >= 0.85


def test_decomposer_prompt_contains_max_sub_queries() -> None:
    """Test DECOMPOSER_PROMPT contains {max_sub_queries} and formats cleanly (Issue 3)."""
    from backend.chatbot_rag.decomposer import DECOMPOSER_PROMPT
    assert "{max_sub_queries}" in DECOMPOSER_PROMPT
    formatted = DECOMPOSER_PROMPT.format(max_sub_queries=3)
    assert "Tối đa không quá 3 sub-queries" in formatted


def test_citation_post_verification_replaces_hallucinated_tags() -> None:
    """Test post-check verification catches hallucinated clauses not in retrieved chunks (Issue 6)."""
    from schemas.rag import DocumentChunk, ScoredChunk
    from schemas.chatbot import CitationRef
    generator = ChatbotGenerator()
    chunk = DocumentChunk(
        chunk_id="DEMO_P1#C1",
        text="Quy định đổi điểm trả",
        source_ref="policy:DEMO_P1:v1.0:C1",
        metadata={"clause_id": "C1", "policy_id": "DEMO_P1", "citation_tag": "([C1] thuộc DEMO_P1)"},
    )
    sc = ScoredChunk(chunk=chunk, score=0.9)
    citations = [
        CitationRef(policy_id="DEMO_P1", clause_id="C1", text="Quy định đổi điểm trả", source_ref="policy:DEMO_P1:v1.0:C1", score=0.9)
    ]

    answer_with_hallucination = "Theo quy định ([UNKNOWN_CLAUSE] thuộc BOGUS_POLICY), tài xế phải báo tổng đài."
    fixed_answer, verified_citations = generator._verify_and_align_citations(
        answer=answer_with_hallucination,
        scored_chunks=[sc],
        citations=citations,
    )
    # The hallucinated tag should be replaced by the valid retrieved citation tag
    assert "([C1] thuộc DEMO_P1)" in fixed_answer
    assert "UNKNOWN_CLAUSE" not in fixed_answer




def test_deduplicate_chunks_does_not_mutate_cached_chunks():
    """Merged citations of one request must not leak into the shared vector-store chunks."""
    from backend.chatbot_rag.deduplicator import deduplicate_chunks
    from schemas.rag import DocumentChunk, ScoredChunk

    text = "Tài xế phải báo sự cố hư hỏng xe cho điều phối ngay khi phát sinh."
    a = ScoredChunk(chunk=DocumentChunk(chunk_id="a", text=text, source_ref="a", metadata={"clause_id": "A1", "policy_id": "P_01"}), score=0.9)
    b = ScoredChunk(chunk=DocumentChunk(chunk_id="b", text=text, source_ref="b", metadata={"clause_id": "B1", "policy_id": "P_02"}), score=0.8)

    merged = deduplicate_chunks([a, b])
    assert len(merged) == 1 and "B1" in merged[0].chunk.metadata["citation_tag"]
    assert "merged_clauses" not in a.chunk.metadata and "citation_tag" not in a.chunk.metadata

    alone = deduplicate_chunks([a])
    assert "B1" not in alone[0].chunk.metadata["citation_tag"]
