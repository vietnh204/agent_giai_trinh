"""Không trộn vector NIM với vector hash trong PolicyVectorRepository; index tự dựng lại khi NIM hoạt động lại."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter
from backend.config import get_settings
from backend.db.vector_store import PolicyVectorRepository
from schemas.rag import RetrievalFilter

DATA = Path("data/synthetic_100")


class _StubEmbeddings:
    """Mỗi lượt gọi lấy hành vi kế tiếp ('ok' | 'fail'); hết danh sách thì lặp hành vi cuối."""

    def __init__(self, behaviors: list[str]) -> None:
        self.behaviors = behaviors
        self.calls: list[dict] = []

    def create(self, **kwargs):
        b = self.behaviors[min(len(self.calls), len(self.behaviors) - 1)]
        self.calls.append(kwargs)
        if b == "fail":
            raise TimeoutError("Request timed out.")
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0, 0.0]) for _ in kwargs["input"]])


def _repo(behaviors: list[str]) -> tuple[PolicyVectorRepository, _StubEmbeddings]:
    s = get_settings().model_copy(
        update={"enable_nim_embeddings": True, "nvidia_api_key": "test-key", "data_dir": DATA}
    )
    repo = PolicyVectorRepository(settings=s, data_dir=DATA)
    stub = _StubEmbeddings(behaviors)
    repo.embedder._client = SimpleNamespace(embeddings=stub)
    return repo, stub


def _flt() -> RetrievalFilter:
    return RetrievalFilter(
        tenant_id="DEMO_TENANT", market="VN", use_case_code="DEMO_TRIP_ROUTE_REVIEW",
        target_time=datetime.now(timezone.utc),
    )


def test_no_dense_when_query_and_index_use_different_vector_spaces():
    # Index dựng bằng NIM (lượt 1 ok); lượt embed câu hỏi lỗi -> vector hash -> không được trộn.
    repo, stub = _repo(["ok", "fail"])
    query = "mất tín hiệu GPS giả mạo vị trí không gian vector khác nhau"
    got = asyncio.run(repo.search_hybrid(query=query, filters=_flt(), top_k=10))
    assert repo._index_source == "nim" and got

    cands = repo.filter_clauses(_flt())
    expected = dict(zip((c.chunk_id for c in cands), repo._bm25(query, cands)))
    for sc in got:
        assert abs(sc.score - expected[sc.chunk.chunk_id]) < 1e-9  # chỉ có điểm BM25, không có dense

    # Timeout riêng: batch index dài, câu hỏi đơn ngắn
    assert stub.calls[0]["timeout"] == 15.0 and stub.calls[1]["timeout"] == 3.0


def test_index_rebuilt_with_nim_when_nim_recovers():
    # NIM lỗi lúc dựng index -> index hash. NIM hoạt động lại -> dựng lại index bằng NIM rồi dùng dense.
    repo, _ = _repo(["fail", "ok"])
    asyncio.run(repo.ensure_indexed())
    assert repo._index_source == "hash"

    repo.embedder._api_cooldown_until = 0.0  # hết thời gian chờ
    got = asyncio.run(repo.search_hybrid(query="mất tín hiệu GPS dựng lại index", filters=_flt(), top_k=5))
    assert repo._index_source == "nim"
    assert got and got[0].score >= 0.85  # dense (cosine 1.0 x trọng số 0.85 của NIM) đã được dùng


def _scores(repo, query, **kw):
    return [s.score for s in asyncio.run(repo.search_hybrid(query=query, filters=_flt(), top_k=5, **kw))]


def test_dense_weight_follows_vector_space():
    q = "mất tín hiệu GPS trọng số dense theo không gian vector"
    nim_repo, _ = _repo(["ok"])  # mọi vector NIM giả đều [1,0,0]
    assert _scores(nim_repo, q) == _scores(nim_repo, q, dense_weight=0.85)  # NIM -> 0.85

    s = get_settings().model_copy(update={"enable_nim_embeddings": False, "data_dir": DATA})
    hash_repo = PolicyVectorRepository(settings=s, data_dir=DATA)
    assert _scores(hash_repo, q) == _scores(hash_repo, q, dense_weight=0.0)  # hash -> 0, chỉ còn BM25
    assert _scores(hash_repo, q) != _scores(hash_repo, q, dense_weight=0.6)  # không còn 0.6 như trước


def test_bm25_ranks_rare_terms_and_normalizes():
    s = get_settings().model_copy(update={"enable_nim_embeddings": False, "data_dir": DATA})
    repo = PolicyVectorRepository(settings=s, data_dir=DATA)
    texts = ["xe hỏng giữa đường", "xe taxi chạy nhanh", "biên lai sửa xe hỏng ắc quy"]
    chunks = [SimpleNamespace(chunk_id=str(i), text=t) for i, t in enumerate(texts)]
    scores = repo._bm25("ắc quy xe", chunks)
    assert max(scores) == 1.0 and scores.index(1.0) == 2  # từ hiếm (ắc quy) quyết định, điểm cao nhất = 1
    assert repo._bm25("zzz", chunks) == [0.0, 0.0, 0.0]  # không trùng từ nào -> 0


def test_client_retries_once():
    s = get_settings().model_copy(update={"enable_nim_embeddings": True, "nvidia_api_key": "test-key"})
    assert ChatbotEmbeddingAdapter(settings=s)._client.max_retries == 1
