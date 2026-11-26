"""Guardrail: từ khóa chạy trước semantic. Quyết định phải giống logic cũ; câu có từ khóa không gọi embed."""
from __future__ import annotations

from backend.chatbot_rag.guardrail import DOMAIN_ANCHORS, DomainRelevanceGuardrail, is_greeting

DIM = len(DOMAIN_ANCHORS) + 1  # chiều cuối là vector trực giao với mọi anchor


def _stub_embed(calls: list[list[str]]):
    """Anchor i -> e_i. Câu có marker 'SEM' -> e_0 (cosine 1 với anchor 0). Câu còn lại -> e_last (cosine 0)."""
    def embed(texts: list[str]) -> list[list[float]]:
        calls.append(list(texts))
        out = []
        for t in texts:
            v = [0.0] * DIM
            if t in DOMAIN_ANCHORS:
                v[DOMAIN_ANCHORS.index(t)] = 1.0
            elif "SEM" in t:
                v[0] = 1.0
            else:
                v[DIM - 1] = 1.0
            out.append(v)
        return out
    return embed


def _old_decision(g: DomainRelevanceGuardrail, query: str, context: str, sem_yes: bool) -> bool:
    """Logic cũ: greeting -> misuse -> semantic -> keyword."""
    cleaned = query.strip()
    if is_greeting(cleaned):
        return True
    from backend.chatbot_rag.guardrail import MISUSE_PATTERNS
    if MISUSE_PATTERNS.search(cleaned):
        return False
    if sem_yes:
        return True
    return g._check_keyword_relevance(cleaned, context)


CASES = [
    ("tài xế bị mất GPS giữa đường", ""),
    ("giải trình chuyến đi", ""),
    ("SEM hôm nay trời đẹp", ""),
    ("thời tiết hôm nay thế nào", ""),
    ("SEM thời tiết hôm nay", ""),
    ("bán hàng online có lãi không", ""),
    ("đó có bắt buộc không", "giải trình chuyến đi"),
    ("đó có bắt buộc không", ""),
    ("xin chào", ""),
    ("", ""),
]


def test_decisions_match_old_order_and_skip_embed_for_keyword_queries():
    for query, context in CASES:
        calls: list[list[str]] = []
        g = DomainRelevanceGuardrail(embed_fn=_stub_embed(calls))
        calls.clear()  # bỏ lượt embed anchor lúc khởi tạo
        got, _ = g.check_domain_relevance(query, context=context)
        sem_yes = "SEM" in query
        want = _old_decision(g, query, context, sem_yes)
        assert got == want, (query, context, got, want)

        query_embeds = [c for c in calls if query.strip() in c]
        has_kw = g._check_keyword_relevance(query.strip(), context)
        if has_kw or is_greeting(query.strip()) or not query.strip():
            assert not query_embeds, f"không cần embed nhưng đã gọi: {query!r}"
        else:
            assert query_embeds, f"thiếu lượt embed semantic: {query!r}"
