"""Assessment RAG: lấy nhiều candidate rồi mới rerank + cắt top_k (không cắt sớm ở loader)."""
from __future__ import annotations

from pathlib import Path

from backend.config import get_settings
from backend.loaders.common import read_jsonl
from backend.rag import PolicyRetriever

DATA = Path("data/synthetic_100")
CASE = read_jsonl(DATA / "cases.jsonl")[0]


class _StubReranker:
    """Đẩy một clause cố định lên đầu, không gọi mạng."""

    def __init__(self, favourite: str, clause_ids: list[str]) -> None:
        self.favourite_idx = clause_ids.index(favourite)

    def rerank(self, query, passages, top_k=None):
        scored = [(i, 1.0 if i == self.favourite_idx else 0.0) for i in range(len(passages))]
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k] if top_k else scored


def _retriever(api_key: str) -> PolicyRetriever:
    s = get_settings().model_copy(update={"nvidia_api_key": api_key})
    return PolicyRetriever(settings=s, data_dir=DATA)


def test_without_rerank_returns_top_k_only():
    got = _retriever("").retrieve(CASE, query="xe hỏng giữa đường")
    assert len(got) == 5


def test_rerank_can_promote_clause_outside_lexical_top5():
    r = _retriever("dummy-key")
    lexical = [c.clause_id for c in _retriever("").retrieve(CASE, query="xe hỏng giữa đường", top_k=25)]
    assert len(lexical) == 25
    favourite = lexical[20]  # nằm ngoài top-5 lexical
    r.reranker = _StubReranker(favourite, lexical)
    got = r.retrieve(CASE, query="xe hỏng giữa đường")
    assert len(got) == 5
    assert got[0].clause_id == favourite
