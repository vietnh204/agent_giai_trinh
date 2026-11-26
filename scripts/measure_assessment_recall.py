"""Đo recall chọn clause của luồng Assessment (xếp hạng lexical, KHÔNG gọi LLM/API).

Chạy: python -m scripts.measure_assessment_recall data/synthetic_100 data/test

Nhãn: ``applicable_clause_ids`` trong gold_labels.jsonl. R1-R3 là clause chung (gần như case nào
cũng có) nên báo cả recall "đặc thù" (bỏ R1-R3). Cột ``pool`` = trần: nếu gold không nằm trong pool
thì lỗi do lọc scope/thời gian, không phải do xếp hạng.
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from backend.config import get_settings
from backend.loaders.common import read_jsonl
from backend.loaders.policy_loader import PolicyLoader
from backend.rag import PolicyRetriever

GENERIC = {"R1", "R2", "R3"}
KS = (5, 10, 25, 10**6)  # 10**6 = toàn bộ pool sau khi lọc scope
QUERIES = {
    "A hiện tại   (giải trình)": lambda c, t: t,
    "B đề xuất    (flag_reason + giải trình)": lambda c, t: f"{c['flag_reason']} {t}".strip(),
}


def _latest_text(rows: list[dict]) -> dict[str, str]:
    best: dict[str, dict] = {}
    for r in rows:
        if r["case_id"] not in best or r["version"] > best[r["case_id"]]["version"]:
            best[r["case_id"]] = r
    return {k: v.get("text", "") for k, v in best.items()}


def _ranked_ids(loader: PolicyLoader, case: dict, query: str) -> list[str]:
    return [p["clause_id"] for p in loader.load_applicable(case, query=query, limit=10**6)]


def diagnose(loader: PolicyLoader, cases: dict, texts: dict) -> None:
    """Không cần nhãn: top-5 có đổi theo case không? (giải trình rỗng -> query rỗng -> xếp theo clause_id)."""
    empty = [c for cid, c in cases.items() if not texts.get(cid, "").strip()]
    print(f"\nChẩn đoán không nhãn: {len(cases)} case, {len(empty)} giải trình rỗng")
    for name, qfn in QUERIES.items():
        for tag, group in (("tất cả", list(cases.values())), ("giải trình rỗng", empty)):
            if not group:
                continue
            sets = {tuple(_ranked_ids(loader, c, qfn(c, texts.get(c["case_id"], "")))[:5]) for c in group}
            print(f"  [{name}] {tag}: {len(group)} case -> {len(sets)} bộ top-5 khác nhau")
    print(f"  top-5 khi query rỗng: {_ranked_ids(loader, empty[0], '')[:5] if empty else '-'}")


def run_real_rerank(dd: Path, gold: list[dict], cases: dict, texts: dict) -> None:
    """D: retrieve() thật có rerank NIM (gọi API, ~1 lần/case). Đếm lần rerank trả điểm phẳng = lỗi/fallback."""
    real = PolicyRetriever(settings=get_settings(), data_dir=dd)
    if not real.settings.nvidia_api_key:
        print("\n[D] bỏ qua: không có NVIDIA_API_KEY")
        return
    stats = {"calls": 0, "flat": 0}
    orig = real.reranker.rerank

    def spy(query, passages, top_k=None):
        out = orig(query, passages, top_k)
        stats["calls"] += 1
        stats["flat"] += len({s for _, s in out}) <= 1  # RerankAdapter trả 0.5 đồng loạt khi lỗi/404
        return out

    real.reranker.rerank = spy

    def one(g):
        c = cases[g["case_id"]]
        return g, {x.clause_id for x in real.retrieve(c, query=texts.get(g["case_id"], ""), top_k=5)}

    with ThreadPoolExecutor(max_workers=4) as ex:
        got = list(ex.map(one, gold))
    sp = [(set(g["applicable_clause_ids"]) - GENERIC, ids) for g, ids in got]
    sp = [(s, ids) for s, ids in sp if s]
    print("\n[D retrieve() thật + rerank NIM, k=5]")
    print(f"  recall_spec {sum(len(s & i) / len(s) for s, i in sp) / len(sp):.3f} | "
          f"full_spec {sum(s <= i for s, i in sp) / len(sp):.3f} | "
          f"any_spec {sum(bool(s & i) for s, i in sp) / len(sp):.3f}")
    print(f"  rerank gọi {stats['calls']} lần, trả điểm phẳng (lỗi/fallback) {stats['flat']} lần")


def run(dd: Path, rerank: bool = False) -> None:
    cases = {c["case_id"]: c for c in read_jsonl(dd / "cases.jsonl")}
    texts = _latest_text(read_jsonl(dd / "explanations.jsonl"))
    gold = [g for g in read_jsonl(dd / "gold_labels.jsonl") if g["applicable_clause_ids"]]
    loader = PolicyLoader(data_dir=dd)
    if not gold:
        print(f"\n=== {dd} | KHÔNG có nhãn applicable_clause_ids -> không tính được recall ===")
        diagnose(loader, cases, texts)
        return
    n_empty = sum(1 for g in gold if not texts.get(g["case_id"], "").strip())
    pool = len(_ranked_ids(loader, cases[gold[0]["case_id"]], ""))
    print(f"\n=== {dd} | {len(gold)} case có gold clause ({n_empty} giải trình rỗng) | pool ~{pool} clause ===")
    print(f"mốc ngẫu nhiên: recall@5 ~{5 / pool:.2f}, @10 ~{10 / pool:.2f}, @25 ~{25 / pool:.2f}")
    diagnose(loader, cases, texts)

    for name, qfn in QUERIES.items():
        rows = []  # (gold_all, gold_specific, ranked_ids)
        for g in gold:
            case = cases[g["case_id"]]
            ranked = _ranked_ids(loader, case, qfn(case, texts.get(g["case_id"], "")))
            ids = set(g["applicable_clause_ids"])
            rows.append((ids, ids - GENERIC, ranked))
        # Cùng một tập mẫu cho mọi k để so sánh được: bỏ case có gold đặc thù rỗng khỏi cột đặc thù
        print(f"\n[{name}]")
        print(f"{'k':>6} | {'recall_all':>10} | {'recall_spec':>11} | {'full_spec':>9} | {'any_spec':>8}")
        spec_rows = [r for r in rows if r[1]]
        for k in KS:
            ra = sum(len(a & set(r[:k])) / len(a) for a, _, r in rows) / len(rows)
            rs = sum(len(s & set(r[:k])) / len(s) for _, s, r in spec_rows) / len(spec_rows)
            full = sum(s <= set(r[:k]) for _, s, r in spec_rows) / len(spec_rows)
            anyh = sum(bool(s & set(r[:k])) for _, s, r in spec_rows) / len(spec_rows)
            label = "pool" if k == 10**6 else str(k)
            print(f"{label:>6} | {ra:10.3f} | {rs:11.3f} | {full:9.3f} | {anyh:8.3f}")
        print(f"(cột đặc thù tính trên {len(spec_rows)} case)")

    # C: đường chạy thật PolicyRetriever.retrieve(); xóa key để chắc chắn không gọi rerank/mạng
    real = PolicyRetriever(settings=get_settings().model_copy(update={"nvidia_api_key": ""}), data_dir=dd)
    print("\n[C retrieve() thật, không rerank]  (k=5 là kết quả judge nhận được khi không có key)")
    print(f"{'k':>6} | {'recall_spec':>11} | {'full_spec':>9}")
    for k in (5, 25):
        got = [(g, {c.clause_id for c in real.retrieve(cases[g["case_id"]], query=texts.get(g["case_id"], ""), top_k=k)})
               for g in gold]
        sp = [(set(g["applicable_clause_ids"]) - GENERIC, ids) for g, ids in got]
        sp = [(s, ids) for s, ids in sp if s]
        print(f"{k:>6} | {sum(len(s & i) / len(s) for s, i in sp) / len(sp):11.3f} | "
              f"{sum(s <= i for s, i in sp) / len(sp):9.3f}")
    if rerank:
        run_real_rerank(dd, gold, cases, texts)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--rerank"]
    for d in args or ["data/synthetic_100"]:
        run(Path(d), rerank="--rerank" in sys.argv)
