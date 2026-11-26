"""NIM embedding lỗi: chỉ tạm dừng, không tắt vĩnh viễn; hết thời gian chờ thì thử lại NIM."""
from __future__ import annotations

from types import SimpleNamespace

from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter
from backend.config import get_settings


class _FlakyEmbeddings:
    def __init__(self, fail_first: int) -> None:
        self.fail_first = fail_first
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        if self.calls <= self.fail_first:
            raise TimeoutError("Request timed out.")
        return SimpleNamespace(data=[SimpleNamespace(embedding=[0.5, 0.5, 0.5]) for _ in kwargs["input"]])


def _adapter(fail_first: int) -> tuple[ChatbotEmbeddingAdapter, _FlakyEmbeddings]:
    s = get_settings().model_copy(update={"enable_nim_embeddings": True, "nvidia_api_key": "test-key"})
    ad = ChatbotEmbeddingAdapter(settings=s)
    stub = _FlakyEmbeddings(fail_first)
    ad._client = SimpleNamespace(embeddings=stub)
    return ad, stub


def test_timeout_is_temporary_not_permanent():
    ad, stub = _adapter(fail_first=1)
    v1 = ad.embed(["câu thử cooldown A"])  # lỗi -> vector nội bộ
    assert len(v1[0]) == ad.settings.vector_dimension
    assert ad._api_disabled is True

    # Trong thời gian chờ không gọi NIM nữa
    calls_before = stub.calls
    ad.embed(["câu thử cooldown B"])
    assert stub.calls == calls_before

    # Hết thời gian chờ -> thử lại NIM và dùng vector NIM
    ad._api_cooldown_until = 0.0
    v3 = ad.embed(["câu thử cooldown C"])
    assert v3 == [[0.5, 0.5, 0.5]]
    assert ad._api_disabled is False


def test_embedding_recovers_without_restart():
    ad, stub = _adapter(fail_first=2)
    ad.embed(["câu thử recover 1"])  # lỗi lần 1
    ad._api_cooldown_until = 0.0
    ad.embed(["câu thử recover 2"])  # lỗi lần 2
    ad._api_cooldown_until = 0.0
    assert ad.embed(["câu thử recover 3"]) == [[0.5, 0.5, 0.5]]
