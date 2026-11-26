"""Đánh giá RETRIEVAL thuần (Query -> Retrieve), không sinh câu trả lời, trên tất cả câu hỏi có nhãn clause.

Chạy: python -m scripts.measure_retrieval [data/test]

Metric có nhãn: Hit Rate@K, MRR, Recall@K, Precision@K (Context Precision). Context Relevancy cần LLM chấm nên không tính ở đây.
Bốn cấu hình: Stage 1 bằng hash hoặc NIM embedding, mỗi loại có/không rerank NIM. Candidate Stage 1 = 15.
Câu multi-turn bị loại (cần lịch sử để viết lại câu); câu ghép được đo trên câu gốc, không qua tách sub-query.
"""
from __future__ import annotations

import asyncio
import collections
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from backend.chatbot_rag.embedding import _EMBED_CACHE
from backend.chatbot_rag.reranker import ChatbotReranker
from backend.config import get_settings
from backend.db.vector_store import PolicyVectorRepository
from backend.loaders.common import read_jsonl
from schemas.rag import RetrievalFilter

N_CAND = 15
KS = (1, 3, 5, 10, 15)
THRESH, TOP_K, CUTOFF = 0.45, 4, 0.85  # giống pipeline
EXPECTED = re.compile(r"(DEMO_POLICY_\d+):([A-Z0-9_]+)")
SCOPE = {"tenant_id": "DEMO_TENANT", "market": "VN", "use_case_code": "DEMO_TRIP_ROUTE_REVIEW"}
SKIP_TYPES = {"guardrail_off_topic", "guardrail_security", "greeting"}


def load_questions(dd: Path) -> tuple[list[dict], dict]:
    qs, seen, skipped = [], set(), collections.Counter()

    def add(question, rel, group, abstain=False, scope=None):
        key = " ".join(question.casefold().split())
        if key in seen:
            skipped["trùng câu"] += 1
            return
        seen.add(key)
        qs.append({"q": question, "rel": rel, "group": group, "abstain": abstain, "scope": scope or SCOPE})

    for r in read_jsonl(dd / "rag_eval.jsonl"):
        if r.get("history"):
            skipped["multi-turn"] += 1
        elif r.get("should_answer") and r.get("acceptable_refs"):
            rel = {(p[1], p[-1]) for p in (x.split(":") for x in r["acceptable_refs"]) if len(p) >= 4}
            add(r["question"], rel, "rag_eval", scope=r.get("scope"))
    for name in ("test_user_queries_100", "test_user_queries_new_100", "test_bias_queries_50"):
        for r in read_jsonl(dd / "eval" / f"{name}.jsonl"):
            exp = r.get("expected_policy_clause", "") or ""
            if r.get("type") in SKIP_TYPES:
                skipped["guardrail/chào hỏi"] += 1
            elif "ABSTAIN" in exp:
                add(r["query"], set(), "abstain", abstain=True)
            elif EXPECTED.search(exp):
                add(r["query"], set(EXPECTED.findall(exp)), "compound" if r.get("type") == "compound" else
                    ("bias" if name.startswith("test_bias") else "single"))
            else:
                skipped["không có nhãn"] += 1
    return qs, dict(skipped)


def rank_metrics(keys: list[tuple], rel: set) -> dict:
    out = {}
    first = next((i + 1 for i, k in enumerate(keys) if k in rel), None)
    out["mrr"] = 1 / first if first else 0.0
    for k in KS:
        top = keys[:k]
        got = len(rel & set(top))
        out[f"hit@{k}"] = float(got > 0)
        out[f"recall@{k}"] = got / len(rel)
        out[f"prec@{k}"] = got / max(1, len(top))
    return out


def mean_table(rows: list[dict], cols: list[str]) -> str:
    return " | ".join(f"{c} {sum(r[c] for r in rows) / len(rows):.3f}" for c in cols)


def prefetch_nim(ad, queries: list[str]) -> int:
    """Embed trước các câu hỏi bằng NIM (tuần tự, tối đa 6 vòng) để bước tìm kiếm trúng cache."""
    model = ad.settings.nim_model_embed
    for _ in range(6):
        miss = [q for q in queries if (model, "query", q) not in _EMBED_CACHE]
        if not miss:
            break
        ad._api_cooldown_until = 0.0
        with ThreadPoolExecutor(1) as ex:  # tuần tự: gọi song song làm NIM trả 500 hàng loạt
            list(ex.map(lambda q: ad.embed_ex([q]), miss))
    return sum((model, "query", q) not in _EMBED_CACHE for q in queries)


async def run_config(name: str, base, dd: Path, qs: list[dict], nim: bool, rerank: bool) -> None:
    s = base.model_copy(update={"enable_nim_embeddings": nim})
    repo = PolicyVectorRepository(settings=s, data_dir=dd)
    for _ in range(3):
        repo._load_and_index_sync(force=True)
        if repo._index_source == ("nim" if nim else "hash"):
            break
        repo.embedder._api_cooldown_until = 0.0
    if repo._index_source != ("nim" if nim else "hash"):
        print(f"\n### {name}: BỎ QUA - index không dựng được bằng nguồn mong muốn ({repo._index_source})")
        return
    missing = prefetch_nim(repo.embedder, [q["q"] for q in qs]) if nim else 0
    # Lỗi lúc prefetch để lại cooldown 60 s; embed_ex bỏ qua cả cache khi đang cooldown -> cả lượt tìm kiếm rơi về lexical.
    repo.embedder._api_cooldown_until = 0.0

    sem = asyncio.Semaphore(4)
    rr = ChatbotReranker(settings=s) if rerank else None
    fallbacks = {"n": 0}
    if rr:
        orig = rr._fallback_score
        rr._fallback_score = lambda q, p: (fallbacks.__setitem__("n", fallbacks["n"] + 1), orig(q, p))[1]

    async def one(item):
        flt = RetrievalFilter(**item["scope"], target_time=datetime.now(timezone.utc))
        got = await repo.search_hybrid(query=item["q"], filters=flt, top_k=N_CAND)
        res = {"item": item, "s1": [(c.chunk.metadata["policy_id"], c.chunk.metadata["clause_id"]) for c in got]}
        if rr and got:
            async with sem:
                passages = [f"{c.chunk.metadata.get('title', '')} {c.chunk.text}".strip() for c in got]
                scores = await rr._score_passages(item["q"], passages)
            order = sorted(range(len(got)), key=lambda i: -scores[i])
            res["rr"] = [res["s1"][i] for i in order]
            kept = [(i, scores[i]) for i in order if scores[i] >= THRESH][:TOP_K]
            if kept and kept[0][1] >= CUTOFF:
                kept = [(i, sc) for i, sc in kept if sc >= CUTOFF]
            res["ctx"] = [res["s1"][i] for i, _ in kept]
        return res

    results = await asyncio.gather(*(one(i) for i in qs))
    ans = [r for r in results if not r["item"]["abstain"]]
    print(f"\n### {name}  (index={repo._index_source}; câu NIM embed thất bại: {missing}"
          + (f"; rerank rơi về lexical: {fallbacks['n']}" if rr else "") + ")")
    cols = [f"hit@{k}" for k in KS] + ["mrr"] + [f"recall@{k}" for k in (5, 10, 15)] + ["prec@5"]
    for label, rows in [("TẤT CẢ", ans)] + [(g, [r for r in ans if r["item"]["group"] == g])
                                             for g in ("single", "compound", "rag_eval", "bias")]:
        if rows:
            print(f"  Stage 1 [{label:8s} n={len(rows):3d}] " + mean_table([rank_metrics(r["s1"], r["item"]["rel"]) for r in rows], cols))
    if rr:
        print("  --- sau rerank (xếp hạng 15 candidate theo điểm rerank) ---")
        for label, rows in [("TẤT CẢ", ans)] + [(g, [r for r in ans if r["item"]["group"] == g])
                                                 for g in ("single", "compound", "rag_eval", "bias")]:
            if rows:
                print(f"  Rerank  [{label:8s} n={len(rows):3d}] " + mean_table([rank_metrics(r["rr"], r["item"]["rel"]) for r in rows], cols[:6]))
        ctx = [r for r in ans]
        hit = sum(bool(r["item"]["rel"] & set(r["ctx"])) for r in ctx) / len(ctx)
        rec = sum(len(r["item"]["rel"] & set(r["ctx"])) / len(r["item"]["rel"]) for r in ctx) / len(ctx)
        prec = [len(r["item"]["rel"] & set(r["ctx"])) / len(r["ctx"]) for r in ctx if r["ctx"]]
        noctx = sum(not r["ctx"] for r in ctx) / len(ctx)
        print(f"  Ngữ cảnh cuối (ngưỡng {THRESH}, top {TOP_K}, cutoff {CUTOFF}): hit {hit:.3f} | recall {rec:.3f} | "
              f"precision {sum(prec) / max(1, len(prec)):.3f} | không có ngữ cảnh {noctx:.3f}")
        ab = [r for r in results if r["item"]["abstain"]]
        if ab:
            print(f"  Câu ABSTAIN (n={len(ab)}): không có ngữ cảnh cuối (đúng) = {sum(not r['ctx'] for r in ab) / len(ab):.3f}")


async def main(dd: Path) -> None:
    qs, skipped = load_questions(dd)
    n_ans = sum(not q["abstain"] for q in qs)
    print(f"{len(qs)} câu ({n_ans} có clause kỳ vọng, {len(qs) - n_ans} ABSTAIN) | bỏ qua: {skipped}")
    base = get_settings().model_copy(update={"data_dir": dd, "chatbot_retriever_candidates": N_CAND, "chatbot_warm_index": False})
    await run_config("1. Stage 1 hash (không mạng)", base, dd, qs, nim=False, rerank=False)
    await run_config("2. hash + rerank NIM (luồng gốc)", base, dd, qs, nim=False, rerank=True)
    await run_config("3. Stage 1 NIM embedding", base, dd, qs, nim=True, rerank=False)
    await run_config("4. NIM + rerank NIM (luồng hiện tại)", base, dd, qs, nim=True, rerank=True)


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/test")))
