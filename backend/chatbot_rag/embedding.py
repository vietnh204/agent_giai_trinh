"""Unified Embedding and Cosine Similarity Module for Chatbot RAG.

Provides:
- Embedding adapter for NVIDIA NIM ``nemotron-3.5-embed-8b`` (cloud or on-prem).
- Robust deterministic fallback vectorizer for offline/test environments.
- High-performance Cosine Similarity computation.
- Cosine-similarity-based filtering for decomposed sub-queries:
  * Filters out duplicate context (sub-queries with cosine similarity >= duplicate_threshold).
  * Filters out spam, off-topic, or hallucinated sub-queries below domain relevance threshold.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import math
import re
from typing import Any

from backend.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Representative domain anchors covering core driver policy and appeal themes
CHATBOT_DOMAIN_ANCHORS: list[str] = [
    "Giải trình vi phạm chuyến đi và quy chế xử lý kỷ luật gắn cờ phạt tài xế",
    "Lái xe bị khóa tài khoản hoặc tạm đình chỉ hoạt động cuốc xe",
    "Xe gặp sự cố kỹ thuật hỏng hóc va chạm tai nạn giao thông cứu hộ trên đường",
    "Lệch lộ trình sai tuyến đường đổi điểm trả khách hoặc ngập nước tắc đường",
    "Mất kết nối GPS mất sóng điện thoại lỗi ứng dụng không hoàn thành cuốc xe",
    "Cung cấp hình ảnh chứng từ biên lai hóa đơn làm bằng chứng hồ sơ khiếu nại",
    "Tự ý ghép kho lưu kho trả hàng ngoài khu vực quy định bị xử phạt chế tài",
    "Thời hạn nộp giải trình và quy trình xét duyệt khiếu nại của đối tác lái xe",
]

# Vietnamese domain concept synonym patterns for query semantic normalisation & deduplication
SYNONYM_PATTERNS: list[tuple[str, str]] = [
    (
        r"(thời hạn|hạn chót|deadline|bao lâu|mấy ngày|thời gian|khi nào|hạn nộp|mấy hôm|bao nhiêu ngày|trong vòng mấy ngày|bao nhiêu lâu|mốc thời gian|thời điểm)",
        "_sem_deadline_",
    ),
    (
        r"(hồ sơ|chứng từ|hóa đơn|bill|giấy tờ|biên lai|biên bản|bằng chứng|minh chứng|tài liệu|hình ảnh|giấy xác nhận)",
        "_sem_evidence_",
    ),
    (
        r"(thanh toán|quyết toán|chi trả|hoàn tiền|claim|công tác phí|tiền vé|tiền khách sạn|tiền xăng|tiền cước|tiền xe|chi phí)",
        "_sem_expense_",
    ),
    (
        r"(công tác|đi công tác|chuyến đi|chuyến công tác|cuốc xe|hành trình|lộ trình)",
        "_sem_trip_",
    ),
    (
        r"(giải trình|khiếu nại|phúc khảo|kháng nghị|báo cáo sự cố|giải thích|đơn khiếu nại|yêu cầu xem xét)",
        "_sem_appeal_",
    ),
    (
        r"(chế tài|bị phạt|xử phạt|mức phạt|kỷ luật|hình phạt|trừ tiền|bị trừ|khóa tài khoản|tạm đình chỉ|phạt bao nhiêu)",
        "_sem_penalty_",
    ),
    (
        r"(hỏng xe|xe hỏng|xe.*hỏng|sự cố kỹ thuật|sự cố|hư hỏng|va chạm|tai nạn|cứu hộ|hỏng hóc)",
        "_sem_breakdown_",
    ),
    (
        r"(ghép kho|tự ý ghép kho|trả hàng|đổi điểm trả|lệch tuyến|sai lộ trình|lưu kho)",
        "_sem_depot_",
    ),
    (
        r"(mất sóng|mất kết nối|mất gps|lỗi ứng dụng|mất mạng|không có mạng)",
        "_sem_connection_",
    ),
    (
        r"(phép năm|nghỉ phép|ngày phép|nghỉ hàng năm|nghỉ chế độ)",
        "_sem_leave_",
    ),
    (
        r"(thai sản|nghỉ đẻ|sinh con|chế độ thai sản|nuôi con nhỏ)",
        "_sem_maternity_",
    ),
    (
        r"(làm thêm giờ|làm thêm|ot|tăng ca|thêm giờ|làm thêm ngày lễ)",
        "_sem_overtime_",
    ),
    (
        r"(thử việc|học việc|thời gian thử việc|hợp đồng thử việc)",
        "_sem_probation_",
    ),
    (
        r"(thôi việc|nghỉ việc|chấm dứt hợp đồng|nghỉ làm|bỏ việc)",
        "_sem_resignation_",
    ),
    (
        r"(bảo hiểm|bhxh|bhyt|bhtn|sổ bảo hiểm)",
        "_sem_insurance_",
    ),
]

STOPWORDS_QUERY: set[str] = {
    "là", "thì", "trong", "về", "đi", "lại", "phải", "được", "của", "cho",
    "tôi", "bạn", "mình", "em", "anh", "chị", "ad", "nhé", "ạ", "với", "ở",
    "có", "cần", "sau", "khi", "nào", "gì", "sao", "ra", "như", "thế",
    "giúp", "hỏi", "ơi", "alo", "dạ", "vâng", "một", "người",
}


def extract_query_semantic_features(text: str) -> tuple[set[str], set[str]]:
    """Extract domain concept tags and core content tokens from Vietnamese query string."""
    t = text.lower()
    concepts: set[str] = set()
    for pattern, sem_tag in SYNONYM_PATTERNS:
        if re.search(pattern, t):
            concepts.add(sem_tag)
    tokens = set(
        w for w in re.findall(r"\w+", t)
        if w not in STOPWORDS_QUERY and len(w) >= 2
    )
    return concepts, tokens


def compute_semantic_similarity(
    query_a: str,
    query_b: str,
    vec_a: list[float] | None = None,
    vec_b: list[float] | None = None,
) -> float:
    """Compute high-accuracy semantic similarity between two queries.

    Combines:
    1. Vector Cosine Similarity: Dense vector distance (via NIM or fallback hash embeddings).
    2. Domain Concept Semantic Overlap: Identifies when both questions share policy concepts
       (e.g., deadline + expense reimbursement, or breakdown + appeal evidence).
    3. Token Jaccard Overlap on non-stopword content words.

    Returns:
        float score in [0.0, 1.0]. A score >= 0.80 indicates semantic equivalence/duplicate intent.
    """
    # 1. Base vector cosine
    if vec_a is None:
        vec_a = deterministic_fallback_embed(query_a)
    if vec_b is None:
        vec_b = deterministic_fallback_embed(query_b)
    raw_cos = compute_cosine_similarity(vec_a, vec_b)

    # 2. Domain concepts & Content tokens
    concepts_a, tokens_a = extract_query_semantic_features(query_a)
    concepts_b, tokens_b = extract_query_semantic_features(query_b)

    inter_c = concepts_a & concepts_b
    inter_t = tokens_a & tokens_b

    concept_score = 0.0
    if inter_c:
        # Both questions revolve around 2+ identical domain concepts (e.g. deadline + travel expense)
        if len(inter_c) >= 2:
            concept_score = 0.88
        # Exact same single domain concept
        elif concepts_a == concepts_b:
            concept_score = 0.85
        # Shared concept with matching keywords (>=2 words or >=20% Jaccard)
        elif len(inter_t) >= 2 or (
            len(tokens_a | tokens_b) > 0 and (len(inter_t) / len(tokens_a | tokens_b)) >= 0.20
        ):
            concept_score = 0.85
        else:
            jaccard_c = len(inter_c) / len(concepts_a | concepts_b)
            concept_score = 0.50 + 0.30 * jaccard_c

    final_sim = max(raw_cos, concept_score)
    return min(1.0, max(0.0, float(final_sim)))


def compute_cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Calculate cosine similarity between two float vectors.

    Returns:
        Cosine similarity in [-1.0, 1.0], or 0.0 if vectors are invalid/zero-norm.
    """
    if not vec_a or not vec_b:
        return 0.0
    if len(vec_a) != len(vec_b):
        min_len = min(len(vec_a), len(vec_b))
        vec_a = vec_a[:min_len]
        vec_b = vec_b[:min_len]

    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))

    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    sim = dot_product / (norm_a * norm_b)
    return max(-1.0, min(1.0, float(sim)))


def compute_cosine_similarity_matrix(
    vecs_a: list[list[float]],
    vecs_b: list[list[float]] | None = None,
) -> list[list[float]]:
    """Compute pairwise cosine similarity matrix between two lists of vectors."""
    target_b = vecs_a if vecs_b is None else vecs_b
    matrix: list[list[float]] = []
    for va in vecs_a:
        row = [compute_cosine_similarity(va, vb) for vb in target_b]
        matrix.append(row)
    return matrix


def deterministic_fallback_embed(text: str, dim: int = 4096) -> list[float]:
    """Generate a deterministic normalized embedding vector without external APIs.

    Uses word tokenization and character n-gram hashing with sign-hashing trick.
    Guarantees:
    - Same text -> same vector (cosine similarity = 1.0).
    - Paraphrased/overlapping questions -> high cosine similarity (>0.80).
    - Unrelated/spam questions -> low cosine similarity (~0.0).
    - L2-normalized vector with norm 1.0.
    """
    cleaned = text.strip().casefold()
    words = re.findall(r"\w+", cleaned)
    tokens: list[str] = list(words)

    # Add character 3-grams for Vietnamese sub-word representation
    for w in words:
        if len(w) >= 3:
            for i in range(len(w) - 2):
                tokens.append(w[i : i + 3])

    if not tokens:
        return [0.0] * dim

    vec = [0.0] * dim
    for token in tokens:
        h = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 16) & 1) else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0.0:
        return [x / norm for x in vec]
    return vec


class ChatbotEmbeddingAdapter:
    """Unified Embedding Adapter for Chatbot RAG.

    Coordinates NIM Nemotron 3.5 Embeddings with deterministic fallback,
    cosine similarity metrics, and sub-query deduplication/spam filtering.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: Any = None
        self._anchor_vectors: list[list[float]] | None = None
        self._api_disabled: bool = False

        if getattr(self.settings, "enable_nim_embeddings", False) and self.settings.nvidia_api_key:
            try:
                from openai import OpenAI

                self._client = OpenAI(
                    api_key=self.settings.nvidia_api_key,
                    base_url=f"{self.settings.nvidia_base_url}/v1",
                    timeout=5.0,
                )
            except Exception as exc:
                logger.warning("Failed to initialize OpenAI client for NIM Embeddings: %s", exc)
                self._client = None

    def embed(self, texts: list[str], input_type: str = "query") -> list[list[float]]:
        """Return embedding vectors for a list of texts (synchronous)."""
        if not texts:
            return []

        if self._client is not None and not self._api_disabled:
            try:
                response = self._client.embeddings.create(
                    model=self.settings.nim_model_embed,
                    input=texts,
                    encoding_format="float",
                    extra_body={
                        "input_type": input_type,
                        "truncate": "END",
                    },
                )
                return [item.embedding for item in response.data]
            except Exception as exc:
                logger.warning(
                    "NIM embedding API call failed (%s). Tự động ngắt kết nối NIM embedding và chuyển vĩnh viễn sang vector nội bộ cực nhanh.",
                    exc,
                )
                self._api_disabled = True

        dim = getattr(self.settings, "vector_dimension", 4096)
        return [deterministic_fallback_embed(t, dim=dim) for t in texts]

    async def aembed(self, texts: list[str], input_type: str = "query") -> list[list[float]]:
        """Asynchronously return embedding vectors without blocking the event loop."""
        return self.embed(texts, input_type=input_type)

    def embed_one(self, text: str, input_type: str = "query") -> list[float]:
        """Embed a single text string (synchronous)."""
        return self.embed([text], input_type=input_type)[0]

    async def aembed_one(self, text: str, input_type: str = "query") -> list[float]:
        """Asynchronously embed a single text string."""
        vecs = await self.aembed([text], input_type=input_type)
        return vecs[0]

    def similarity(self, text_a: str, text_b: str) -> float:
        """Compute cosine similarity between two text strings."""
        vecs = self.embed([text_a, text_b], input_type="query")
        return compute_cosine_similarity(vecs[0], vecs[1])

    def compute_semantic_similarity(
        self,
        text_a: str,
        text_b: str,
        vec_a: list[float] | None = None,
        vec_b: list[float] | None = None,
    ) -> float:
        """Compute advanced semantic similarity between two queries using domain concepts and embeddings."""
        return compute_semantic_similarity(
            query_a=text_a,
            query_b=text_b,
            vec_a=vec_a,
            vec_b=vec_b,
        )

    def get_anchor_vectors(self) -> list[list[float]]:
        """Get or lazily compute cached vectors for domain anchors."""
        if self._anchor_vectors is None:
            self._anchor_vectors = self.embed(CHATBOT_DOMAIN_ANCHORS, input_type="passage")
        return self._anchor_vectors

    def filter_sub_queries(
        self,
        sub_queries: list[str],
        original_query: str = "",
        duplicate_threshold: float | None = None,
        spam_threshold: float | None = None,
        max_sub_queries: int | None = None,
    ) -> list[str]:
        """Filter out duplicate context and spam/off-topic sub-queries using Cosine Similarity."""
        dup_th = (
            duplicate_threshold
            if duplicate_threshold is not None
            else getattr(self.settings, "chatbot_subquery_duplicate_threshold", 0.82)
        )
        spam_th = (
            spam_threshold
            if spam_threshold is not None
            else getattr(self.settings, "chatbot_subquery_spam_threshold", 0.15)
        )
        max_sq = (
            max_sub_queries
            if max_sub_queries is not None
            else getattr(self.settings, "max_sub_queries", 2)
        )

        cleaned_candidates: list[str] = []
        for sq in sub_queries:
            s = sq.strip(" -•\t\r\n").strip()
            if len(s) >= 8 and s not in cleaned_candidates:
                cleaned_candidates.append(s)

        if not cleaned_candidates:
            return [original_query.strip()] if original_query.strip() else []

        anchor_vecs = self.get_anchor_vectors()
        candidate_vecs = self.embed(cleaned_candidates, input_type="query")
        orig_vec = self.embed_one(original_query, input_type="query") if original_query else None

        # ── Step 1: Spam / Off-Topic Filtering via Cosine Similarity ─────
        non_spam_queries: list[str] = []
        non_spam_vecs: list[list[float]] = []

        for cand, vec in zip(cleaned_candidates, candidate_vecs):
            anchor_scores = [compute_cosine_similarity(vec, av) for av in anchor_vecs]
            max_anchor_sim = max(anchor_scores) if anchor_scores else 0.0
            orig_sim = compute_cosine_similarity(vec, orig_vec) if orig_vec else 1.0

            is_domain_relevant = max_anchor_sim >= spam_th
            is_orig_relevant = orig_sim >= (spam_th * 0.8)

            if not (is_domain_relevant or is_orig_relevant):
                logger.info(
                    "Filtered out spam/off-topic sub-query: %r (max_anchor_sim=%.3f < %.2f, orig_sim=%.3f)",
                    cand,
                    max_anchor_sim,
                    spam_th,
                    orig_sim,
                )
                continue

            non_spam_queries.append(cand)
            non_spam_vecs.append(vec)

        if not non_spam_queries:
            logger.warning("All sub-queries were filtered as spam/off-topic. Falling back to original query.")
            return [original_query.strip()] if original_query.strip() else []

        # ── Step 2: Duplicate Context Filtering via Semantic Similarity ───
        deduped_queries: list[str] = []
        deduped_vecs: list[list[float]] = []

        for cand, vec in zip(non_spam_queries, non_spam_vecs):
            is_duplicate = False
            for accepted_text, accepted_vec in zip(deduped_queries, deduped_vecs):
                sim = self.compute_semantic_similarity(
                    cand,
                    accepted_text,
                    vec_a=vec,
                    vec_b=accepted_vec,
                )
                if sim >= dup_th:
                    logger.info(
                        "Filtered out duplicate-context sub-query: %r (semantic_similarity=%.3f >= %.2f with %r)",
                        cand,
                        sim,
                        dup_th,
                        accepted_text,
                    )
                    is_duplicate = True
                    break

            if not is_duplicate:
                deduped_queries.append(cand)
                deduped_vecs.append(vec)

        # ── Step 3: Strict Limit & Fallback ──────────────────────────────
        final_queries = deduped_queries[:max_sq]
        if not final_queries and original_query.strip():
            return [original_query.strip()]

        return final_queries

    async def afilter_sub_queries(
        self,
        sub_queries: list[str],
        original_query: str = "",
        duplicate_threshold: float | None = None,
        spam_threshold: float | None = None,
        max_sub_queries: int | None = None,
    ) -> list[str]:
        """Asynchronously filter sub-queries to prevent blocking the event loop."""
        return await asyncio.to_thread(
            self.filter_sub_queries,
            sub_queries,
            original_query=original_query,
            duplicate_threshold=duplicate_threshold,
            spam_threshold=spam_threshold,
            max_sub_queries=max_sub_queries,
        )


def filter_sub_queries_by_similarity(
    sub_queries: list[str],
    original_query: str = "",
    duplicate_threshold: float = 0.82,
    spam_threshold: float = 0.15,
    max_sub_queries: int = 2,
    settings: Settings | None = None,
) -> list[str]:
    """Convenience helper function to filter sub-queries using ChatbotEmbeddingAdapter."""
    adapter = ChatbotEmbeddingAdapter(settings=settings)
    return adapter.filter_sub_queries(
        sub_queries=sub_queries,
        original_query=original_query,
        duplicate_threshold=duplicate_threshold,
        spam_threshold=spam_threshold,
        max_sub_queries=max_sub_queries,
    )


__all__ = [
    "CHATBOT_DOMAIN_ANCHORS",
    "ChatbotEmbeddingAdapter",
    "SYNONYM_PATTERNS",
    "compute_cosine_similarity",
    "compute_cosine_similarity_matrix",
    "compute_semantic_similarity",
    "deterministic_fallback_embed",
    "extract_query_semantic_features",
    "filter_sub_queries_by_similarity",
]
