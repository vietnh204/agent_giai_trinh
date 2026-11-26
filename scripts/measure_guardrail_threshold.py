"""Đo ngưỡng semantic của guardrail trên data/test/rag_eval.jsonl.

Chạy: python -m scripts.measure_guardrail_threshold [data/test]
Gọi NIM embed 1 lần/câu không có từ khóa (cache theo câu).

Nhãn: route == "out_of_domain" -> phải bị chặn; mọi route khác (rag, greeting) -> phải đi qua.
Mô phỏng pipeline: chào hỏi -> regex lách hệ thống -> từ khóa (kèm các lượt hỏi trước nếu câu có dấu hiệu follow-up)
-> semantic (cosine tối đa với anchor >= ngưỡng).
"""
from __future__ import annotations

import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from backend.chatbot_rag.embedding import ChatbotEmbeddingAdapter
from backend.chatbot_rag.guardrail import MISUSE_PATTERNS, DomainRelevanceGuardrail
from backend.chatbot_rag.pipeline import FOLLOWUP_MARK
from backend.config import get_settings
from backend.loaders.common import read_jsonl

THRESHOLDS = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75]


def _context(row: dict) -> str:
    if not FOLLOWUP_MARK.search(row["question"].casefold()):
        return ""
    turns = [m for m in (row.get("history") or [])[-4:] if str(m.get("role", "")).lower() == "user"]
    return " ".join(m.get("content", "") for m in turns)


BLOCK_TYPES = {"guardrail_off_topic", "guardrail_security"}


def _load(dd: Path) -> list[dict]:
    """Gộp rag_eval + 3 bộ câu hỏi trong eval/ thành {question, expect_block, history, src}."""
    rows = [
        {"question": r["question"], "expect_block": r.get("route") == "out_of_domain",
         "history": r.get("history") or [], "src": "rag_eval", "oos": False}
        for r in read_jsonl(dd / "rag_eval.jsonl")
    ]
    for name in ("test_user_queries_100", "test_user_queries_new_100", "test_bias_queries_50"):
        p = dd / "eval" / f"{name}.jsonl"
        if p.exists():
            rows += [{"question": r["query"], "expect_block": r.get("type") in BLOCK_TYPES,
                      "history": [], "src": name, "oos": r.get("type") == "out_of_scope_policy"} for r in read_jsonl(p)]
    return rows


def main(dd: Path) -> None:
    rows = _load(dd)
    ad = ChatbotEmbeddingAdapter(settings=get_settings())
    g = DomainRelevanceGuardrail(embed_ex_fn=ad.embed_ex)
    print(f"Không gian vector của anchor: {g.anchor_source} (ENABLE_NIM_EMBEDDINGS trong .env quyết định)")

    # Phân loại đường đi: chỉ câu rơi vào nhánh semantic mới phụ thuộc ngưỡng.
    info = []
    for r in rows:
        q, ctx = r["question"].strip(), _context(r)
        if g.is_greeting(q):
            path = "greeting"
        elif MISUSE_PATTERNS.search(q):
            path = "misuse"
        elif g._check_keyword_relevance(q, ctx):
            path = "keyword"
        else:
            path = "semantic"
        info.append({"q": q, "expect_block": r["expect_block"], "oos": r["oos"], "path": path, "score": None})

    sem = [i for i in info if i["path"] == "semantic"]
    print(f"{len(rows)} câu | đường đi: " + ", ".join(
        f"{p}={sum(i['path'] == p for i in info)}" for p in ("greeting", "misuse", "keyword", "semantic")))

    def score(i):
        i["score"] = g._check_semantic_relevance(i["q"])[1]

    with ThreadPoolExecutor(max_workers=4) as ex:
        list(ex.map(score, sem))

    def blocked(i, t):
        if i["path"] in ("greeting", "keyword"):
            return False
        if i["path"] == "misuse":
            return True
        return i["score"] < t

    oos_items = [i for i in info if i["oos"]]
    expect_pass = [i for i in info if not i["expect_block"] and not i["oos"]]
    expect_block = [i for i in info if i["expect_block"]]
    print(f"cần đi qua: {len(expect_pass)} câu ({sum(i['path'] == 'semantic' for i in expect_pass)} phụ thuộc ngưỡng) | "
          f"cần chặn: {len(expect_block)} câu ({sum(i['path'] == 'semantic' for i in expect_block)} phụ thuộc ngưỡng, "
          f"{sum(i['path'] == 'keyword' for i in expect_block)} lọt qua từ khóa bất kể ngưỡng)")

    for label, group in (("cần đi qua", [i for i in sem if not i["expect_block"]]),
                         ("cần chặn", [i for i in sem if i["expect_block"]])):
        sc = sorted(i["score"] for i in group)
        if sc:
            q = lambda p: sc[min(len(sc) - 1, int(p * len(sc)))]  # noqa: E731
            print(f"điểm semantic [{label}] n={len(sc)}: min {sc[0]:.3f} | p10 {q(0.10):.3f} | "
                  f"med {statistics.median(sc):.3f} | p90 {q(0.90):.3f} | max {sc[-1]:.3f}")

    print(f"\n{'ngưỡng':>7} | {'chặn nhầm (hợp lệ có policy)':>29} | {'lọt (cần chặn)':>15} | ngoài corpus bị chặn")
    for t in THRESHOLDS:
        fb = sum(blocked(i, t) for i in expect_pass)
        leak = sum(not blocked(i, t) for i in expect_block)
        mark = "  <- hiện tại" if abs(t - 0.65) < 1e-9 else ""
        oos_b = sum(blocked(i, t) for i in oos_items)
        print(f"{t:7.2f} | {fb:3d}/{len(expect_pass)} = {fb / len(expect_pass):6.1%}            | "
              f"{leak:2d}/{len(expect_block)} = {leak / max(1, len(expect_block)):6.1%}  | "
              f"{oos_b:3d}/{len(oos_items)}{mark}")

    misuse_fb = [i for i in expect_pass if i["path"] == "misuse"]
    print(f"\nTrong số chặn nhầm: {len(misuse_fb)} câu bị regex lách hệ thống chặn (không phụ thuộc ngưỡng), "
          f"{sum(blocked(i, 0.65) for i in expect_pass) - len(misuse_fb)} câu bị chặn do semantic < 0.65")
    print("Câu cần đi qua nhưng bị chặn ở ngưỡng 0.65:")
    for i in expect_pass:
        if blocked(i, 0.65):
            sc = "  regex" if i["score"] is None else f"{i['score']:.3f}"
            print(f"  {i['path']:8s} {sc} | {i['q'][:90]}")
    print("\nCâu ngoài corpus chính sách (không có policy), điểm semantic nếu đi vào nhánh đó:")
    for i in sorted(oos_items, key=lambda x: (x["path"], x["score"] or 0.0)):
        sc = "  -  " if i["score"] is None else f"{i['score']:.3f}"
        print(f"  {i['path']:8s} {sc} | {i['q'][:80]}")
    print("\nCâu cần chặn nhưng lọt ở ngưỡng 0.65:")
    for i in expect_block:
        if not blocked(i, 0.65):
            sc = "" if i["score"] is None else f"{i['score']:.3f}"
            print(f"  {i['path']:8s} {sc} | {i['q'][:90]}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/test"))
