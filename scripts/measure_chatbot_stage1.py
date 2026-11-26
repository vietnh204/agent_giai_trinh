"""Đo Stage 1 của chatbot (search_hybrid) và phân phối cosine của bộ lọc spam: hash vs NIM embedding.

Chạy: python -m scripts.measure_chatbot_stage1 [data/test]
Gọi NIM embed (~200 lần query + 1 lần index). Cần NVIDIA_API_KEY trong .env.
"""
from __future__ import annotations

import asyncio
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

from backend.chatbot_rag.embedding import CHATBOT_DOMAIN_ANCHORS, ChatbotEmbeddingAdapter, compute_cosine_similarity
from backend.config import get_settings
from backend.db.vector_store import PolicyVectorRepository
from backend.loaders.common import read_jsonl
from schemas.rag import RetrievalFilter

KS = (5, 10, 25)


def _refs_to_keys(refs: list[str]) -> set[tuple[str, str]]:
    # "policy:DEMO_POLICY_01:v1.0:R1" -> ("DEMO_POLICY_01", "R1")
    out = set()
    for r in refs:
        parts = r.split(":")
        if len(parts) >= 4:
            out.add((parts[1], parts[-1]))
    return out


async def _stage1(settings, data_dir: Path, rows: list[dict]) -> dict:
    repo = PolicyVectorRepository(settings=settings, data_dir=data_dir)
    await repo.ensure_indexed()
    n_vec = sum(1 for c in repo._chunks if c.vector is not None and any(c.vector))
    hits = {k: 0 for k in KS}
    ranks: list[int | None] = []
    for r in rows:
        s = r["scope"]
        flt = RetrievalFilter(tenant_id=s["tenant_id"], market=s["market"],
                              use_case_code=s["use_case_code"], target_time=datetime.now(timezone.utc))
        got = await repo.search_hybrid(query=r["question"], filters=flt, top_k=max(KS))
        want = _refs_to_keys(r["acceptable_refs"])
        keys = [(sc.chunk.metadata["policy_id"], sc.chunk.metadata["clause_id"]) for sc in got]
        first = next((i + 1 for i, k in enumerate(keys) if k in want), None)
        ranks.append(first)
        for k in KS:
            if first is not None and first <= k:
                hits[k] += 1
    n = len(rows)
    disabled = getattr(repo.embedder, "_api_disabled", False)
    return {"n": n, "indexed_vectors": n_vec, "total_chunks": len(repo._chunks),
            "recall": {k: hits[k] / n for k in KS}, "median_first_rank": statistics.median([x for x in ranks if x]) if any(ranks) else None,
            "api_disabled_mid_run": disabled}


async def _spam_dist(settings, rows: list[dict]) -> dict:
    ad = ChatbotEmbeddingAdapter(settings=settings)
    anchors = ad.get_anchor_vectors()
    on, off = [], []
    for r in rows:
        v = await ad.aembed_one(r["question"], "query")
        best = max(compute_cosine_similarity(v, a) for a in anchors)
        (on if r["should_answer"] else off).append(best)
    return {"on_topic": on, "off_topic": off, "api_disabled": ad._api_disabled}


async def _pair_dist(settings, rows: list[dict]) -> dict:
    """Cosine thô giữa cặp câu: cùng tập clause (paraphrase) vs khác tập clause (không được gộp)."""
    ad = ChatbotEmbeddingAdapter(settings=settings)
    vecs = [await ad.aembed_one(r["question"], "query") for r in rows]
    same, diff = [], []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            if rows[i]["scope"] != rows[j]["scope"]:
                continue
            s = compute_cosine_similarity(vecs[i], vecs[j])
            (same if set(rows[i]["acceptable_refs"]) == set(rows[j]["acceptable_refs"]) else diff).append(s)
    return {"same": same, "diff": diff}


def _summ(xs: list[float]) -> str:
    if not xs:
        return "-"
    xs = sorted(xs)
    q = lambda p: xs[min(len(xs) - 1, int(p * len(xs)))]
    return f"min {xs[0]:.3f} | p10 {q(0.10):.3f} | med {statistics.median(xs):.3f} | p90 {q(0.90):.3f} | max {xs[-1]:.3f}"


async def main(dd: Path) -> None:
    rows = read_jsonl(dd / "rag_eval.jsonl")
    answerable = [r for r in rows if r.get("should_answer") and r.get("acceptable_refs")]
    base = get_settings().model_copy(update={"data_dir": dd})
    hash_s = base.model_copy(update={"enable_nim_embeddings": False})
    nim_s = base.model_copy(update={"enable_nim_embeddings": True})

    print(f"=== {dd} | {len(answerable)} câu có clause đúng / {len(rows)} câu ===")
    for name, s in (("HASH (hiện tại)", hash_s), ("NIM embed", nim_s)):
        res = await _stage1(s, dd, answerable)
        print(f"\n[Stage 1 - {name}] vector index được {res['indexed_vectors']}/{res['total_chunks']} chunk; "
              f"API tắt giữa chừng: {res['api_disabled_mid_run']}")
        print("  " + " | ".join(f"recall@{k} {res['recall'][k]:.3f}" for k in KS)
              + f" | rank đúng đầu tiên (median) {res['median_first_rank']}")

    # Bộ lọc spam: anchor miền dùng cùng bộ câu hỏi (on-topic = should_answer, off-topic = không)
    print("\n=== Bộ lọc spam: max cosine tới anchor miền (ngưỡng hiện tại: 0.15) ===")
    for name, s in (("HASH", hash_s), ("NIM", nim_s)):
        d = await _spam_dist(s, rows)
        below_on = sum(1 for x in d["on_topic"] if x < 0.15) / max(1, len(d["on_topic"]))
        pass_off = sum(1 for x in d["off_topic"] if x >= 0.15) / max(1, len(d["off_topic"]))
        print(f"[{name}] on-topic: {_summ(d['on_topic'])}")
        print(f"[{name}] off-topic: {_summ(d['off_topic'])}")
        print(f"[{name}] on-topic bị lọc nhầm (<0.15): {below_on:.1%} | off-topic lọt qua (>=0.15): {pass_off:.1%} | API tắt: {d['api_disabled']}")

    # Dedup: ngưỡng 0.82 áp lên cosine thô (max với điểm concept). Cặp khác clause không được vượt ngưỡng.
    print("\n=== Dedup: cosine thô giữa cặp câu cùng scope (ngưỡng hiện tại: 0.82) ===")
    for name, s in (("HASH", hash_s), ("NIM", nim_s)):
        p = await _pair_dist(s, answerable)
        over_diff = sum(1 for x in p["diff"] if x >= 0.82) / max(1, len(p["diff"]))
        over_same = sum(1 for x in p["same"] if x >= 0.82) / max(1, len(p["same"]))
        print(f"[{name}] cặp CÙNG clause ({len(p['same'])} cặp): {_summ(p['same'])} | >=0.82: {over_same:.1%}")
        print(f"[{name}] cặp KHÁC clause ({len(p['diff'])} cặp): {_summ(p['diff'])} | >=0.82 (gộp nhầm): {over_diff:.1%}")


if __name__ == "__main__":
    dd = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/test")
    asyncio.run(main(dd))
