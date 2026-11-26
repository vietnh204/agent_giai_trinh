"""So sánh số candidate Stage 1 (25 vs 15) trên data/test/rag_eval.jsonl, cùng một lần chạy.

Chạy: python -m scripts.measure_candidates [data/test]
Gọi NIM: embed query (cache) + rerank 1 lần/câu hỏi (25 passage). Cắt về 15 bằng thứ tự Stage 1,
vì reranker chấm từng passage độc lập nên điểm của 15 passage đầu không đổi.

Đo:
  - recall Stage 1 @15 và @25
  - sau rerank (đúng logic pipeline: ngưỡng 0.45, top 4, cutoff 0.85): có clause đúng trong ngữ cảnh không,
    số câu không có ngữ cảnh nào (no-answer), số câu bị rơi về rerank lexical (lỗi NIM)
  - độ trễ rerank 15 vs 25 passage (xen kẽ, tuần tự)
"""
from __future__ import annotations

import asyncio
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from backend.chatbot_rag.reranker import ChatbotReranker
from backend.config import get_settings
from backend.db.vector_store import PolicyVectorRepository
from backend.loaders.common import read_jsonl
from schemas.rag import RetrievalFilter

SIZES = (15, 25)
THRESH = 0.45
TOP_K = 4
CUTOFF = 0.85


def _keys(refs: list[str]) -> set[tuple[str, str]]:
    out = set()
    for r in refs:
        p = r.split(":")
        if len(p) >= 4:
            out.add((p[1], p[-1]))
    return out


async def main(dd: Path) -> None:
    rows = [r for r in read_jsonl(dd / "rag_eval.jsonl") if r.get("should_answer") and r.get("acceptable_refs")]
    s = get_settings().model_copy(update={"data_dir": dd})
    repo = PolicyVectorRepository(settings=s, data_dir=dd)
    repo._load_and_index_sync()
    rr = ChatbotReranker(settings=s)

    fallback_calls = {"n": 0}
    orig_fb = rr._fallback_score

    def spy_fb(query, passages):
        fallback_calls["n"] += 1
        return orig_fb(query, passages)

    rr._fallback_score = spy_fb

    sem = asyncio.Semaphore(4)

    async def one(r):
        sc = r["scope"]
        flt = RetrievalFilter(tenant_id=sc["tenant_id"], market=sc["market"],
                              use_case_code=sc["use_case_code"], target_time=datetime.now(timezone.utc))
        got = await repo.search_hybrid(query=r["question"], filters=flt, top_k=max(SIZES))
        want = _keys(r["acceptable_refs"])
        keys = [(c.chunk.metadata["policy_id"], c.chunk.metadata["clause_id"]) for c in got]
        async with sem:
            scores = await rr._score_passages(r["question"], [c.chunk.text for c in got])
        return want, keys, got, scores

    before_fb = fallback_calls["n"]
    results = await asyncio.gather(*(one(r) for r in rows))
    rerank_fallbacks = fallback_calls["n"] - before_fb

    n = len(results)
    print(f"=== {dd} | {n} câu có clause đúng | rerank lỗi (fallback lexical): {rerank_fallbacks} ===")
    print(f"{'candidates':>10} | {'stage1 @k':>9} | {'sau rerank hit':>14} | {'no-context':>10} | {'ctx TB':>6}")
    for size in SIZES:
        s1 = 0
        hit = 0
        empty = 0
        ctx_sizes = []
        for want, keys, got, scores in results:
            s1 += bool(want & set(keys[:size]))
            pairs = sorted(zip(got[:size], scores[:size]), key=lambda x: -x[1])
            kept = [(c, sc) for c, sc in pairs if sc >= THRESH][:TOP_K]
            if kept and kept[0][1] >= CUTOFF:  # giống pipeline: nếu điểm đầu >= cutoff thì chỉ giữ >= cutoff
                kept = [(c, sc) for c, sc in kept if sc >= CUTOFF]
            ctx_sizes.append(len(kept))
            if not kept:
                empty += 1
            got_keys = {(c.chunk.metadata["policy_id"], c.chunk.metadata["clause_id"]) for c, _ in kept}
            hit += bool(want & got_keys)
        print(f"{size:>10} | {s1 / n:9.3f} | {hit / n:14.3f} | {empty / n:10.3f} | {statistics.mean(ctx_sizes):6.2f}")

    # Độ trễ: xen kẽ 15/25 passage, tuần tự, trên 10 câu
    sample = rows[:10]
    times = {size: [] for size in SIZES}
    for r in sample:
        sc = r["scope"]
        flt = RetrievalFilter(tenant_id=sc["tenant_id"], market=sc["market"],
                              use_case_code=sc["use_case_code"], target_time=datetime.now(timezone.utc))
        got = await repo.search_hybrid(query=r["question"], filters=flt, top_k=max(SIZES))
        for size in SIZES:
            t0 = time.perf_counter()
            await rr._score_passages(r["question"], [c.chunk.text for c in got[:size]])
            times[size].append((time.perf_counter() - t0) * 1000)
    print("\nĐộ trễ rerank (ms, 10 câu, tuần tự):")
    for size in SIZES:
        v = sorted(times[size])
        print(f"  {size:>2} passage: median {statistics.median(v):.0f} | max {v[-1]:.0f}")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/test")))
