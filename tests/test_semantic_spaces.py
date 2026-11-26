"""Guardrail và bộ lọc sub-query không so vector NIM với vector hash."""
from __future__ import annotations

from types import SimpleNamespace

from backend.chatbot_rag.embedding import CHATBOT_DOMAIN_ANCHORS, ChatbotEmbeddingAdapter
from backend.chatbot_rag.guardrail import DOMAIN_ANCHORS, DomainRelevanceGuardrail
from backend.config import get_settings

DIM = len(DOMAIN_ANCHORS) + 1


def _vec(text: str) -> list[float]:
    """Anchor i -> e_i; câu có marker SEM -> e_0 (cosine 1 với anchor 0); còn lại -> e_last (cosine 0)."""
    v = [0.0] * DIM
    if text in DOMAIN_ANCHORS:
        v[DOMAIN_ANCHORS.index(text)] = 1.0
    elif "SEM" in text:
        v[0] = 1.0
    else:
        v[DIM - 1] = 1.0
    return v


class _SwitchableEmbed:
    """embed_ex_fn giả; nguồn trả về lấy từ ``self.source`` và có thể đổi giữa chừng."""

    def __init__(self, source: str) -> None:
        self.source = source
        self.anchor_calls: list[str] = []

    def __call__(self, texts: list[str]):
        if list(texts) == DOMAIN_ANCHORS:
            self.anchor_calls.append(self.source)
        return [_vec(t) for t in texts], self.source


def test_guardrail_rebuilds_anchors_when_source_changes():
    emb = _SwitchableEmbed("nim")
    g = DomainRelevanceGuardrail(embed_ex_fn=emb)
    assert g.anchor_source == "nim" and emb.anchor_calls == ["nim"]

    # NIM lỗi: câu hỏi được embed bằng hash. Anchor phải dựng lại trong hash, không so với anchor NIM.
    emb.source = "hash"
    ok, _ = g.check_domain_relevance("SEM hôm nay trời đẹp")
    assert ok is True
    assert emb.anchor_calls == ["nim", "hash"] and g.anchor_source == "hash"

    # NIM hoạt động lại: anchor dựng lại bằng NIM.
    emb.source = "nim"
    g.check_domain_relevance("SEM thời tiết hôm nay")
    assert emb.anchor_calls == ["nim", "hash", "nim"] and g.anchor_source == "nim"


def test_guardrail_same_source_does_not_rebuild():
    emb = _SwitchableEmbed("nim")
    g = DomainRelevanceGuardrail(embed_ex_fn=emb)
    g.check_domain_relevance("SEM hôm nay trời đẹp")
    assert emb.anchor_calls == ["nim"]  # chỉ lần khởi tạo


class _Stub:
    def __init__(self, behaviors: list[str]) -> None:
        self.behaviors = behaviors
        self.calls: list[dict] = []

    def create(self, **kwargs):
        b = self.behaviors[min(len(self.calls), len(self.behaviors) - 1)]
        self.calls.append(kwargs)
        if b == "fail":
            raise TimeoutError("Request timed out.")
        return SimpleNamespace(data=[SimpleNamespace(embedding=[1.0, 0.0, 0.0]) for _ in kwargs["input"]])


def _adapter(behaviors: list[str]) -> tuple[ChatbotEmbeddingAdapter, _Stub]:
    s = get_settings().model_copy(update={"enable_nim_embeddings": True, "nvidia_api_key": "test-key"})
    ad = ChatbotEmbeddingAdapter(settings=s)
    stub = _Stub(behaviors)
    ad._client = SimpleNamespace(embeddings=stub)
    return ad, stub


SUBS = ["Giải trình kiểu gì thì được chấp nhận", "Cần đính kèm chứng từ gì khi nộp hồ sơ giải trình"]
ORIG = "Giải trình kiểu gì thì được chấp nhận, và cần đính kèm chứng từ gì?"


def test_sub_query_filter_does_not_mix_sources():
    # Lượt 1 (các sub-query) trả NIM, lượt 2 (câu gốc) lỗi -> hash: nguồn lẫn lộn.
    ad, stub = _adapter(["ok", "fail"])
    mixed = ad.filter_sub_queries(SUBS, original_query=ORIG)

    # Kết quả phải bằng kết quả khi chạy thuần hash.
    pure_hash = ChatbotEmbeddingAdapter(
        settings=get_settings().model_copy(update={"enable_nim_embeddings": False})
    ).filter_sub_queries(SUBS, original_query=ORIG)
    assert mixed == pure_hash
    # Không dựng anchor NIM (sẽ là so sánh chéo): chỉ có 2 lượt embed câu hỏi, không có lượt "passage".
    assert [c["extra_body"]["input_type"] for c in stub.calls] == ["query", "query"]
    assert "nim" not in ad._anchors


def test_nim_anchors_only_cached_when_really_from_nim():
    ad, _ = _adapter(["fail", "ok"])
    assert ad._anchors_for("nim") is None  # NIM lỗi: không lưu vector hash dưới nhãn "nim"
    assert "nim" not in ad._anchors

    ad._api_cooldown_until = 0.0  # hết thời gian chờ
    vecs = ad._anchors_for("nim")
    assert vecs is not None and len(vecs) == len(CHATBOT_DOMAIN_ANCHORS)
    assert ad._anchors["nim"] is vecs
