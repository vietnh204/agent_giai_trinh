"""Benchmark chatbot RAG bằng RAGAS (faithfulness, context precision/recall).

Chạy (từ thư mục gốc): python -m scripts.evaluate_ragas [--limit 20] [--out data/ragas_report.json]
Judge LLM = DeepSeek (OpenAI-compatible) từ .env. Gọi mạng thật, không dùng trong pytest.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import types
from pathlib import Path

# shortcut: ragas 0.4.3 import module đã bị xoá khỏi langchain-community 0.4; stub cho tới khi ragas sửa.
_stub = types.ModuleType("langchain_community.chat_models.vertexai")
_stub.ChatVertexAI = type("ChatVertexAI", (), {})
sys.modules[_stub.__name__] = _stub

from langchain_openai import ChatOpenAI  # noqa: E402
from ragas import EvaluationDataset, evaluate  # noqa: E402
from ragas.llms import LangchainLLMWrapper  # noqa: E402
from ragas.run_config import RunConfig  # noqa: E402
from ragas.metrics import (  # noqa: E402
    Faithfulness,
    LLMContextPrecisionWithoutReference,
    LLMContextRecall,
)

from backend.chatbot_rag import ChatbotRAGPipeline  # noqa: E402
from backend.config import get_settings  # noqa: E402
from schemas.chatbot import ChatbotQueryRequest  # noqa: E402

QUERIES = Path("data/test/eval/test_user_queries_100.jsonl")
POLICIES = Path("data/synthetic_100/policies/metadata.jsonl")
TAG = re.compile(r"\(?\[[A-Z0-9_]+\](?: thuộc DEMO_[A-Z0-9_]+)?\)?")


def clause_texts() -> dict[tuple[str, str], str]:
    out = {}
    for line in POLICIES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            c = json.loads(line)
            if c["status"] == "APPROVED":
                out[(c["policy_id"], c["clause_id"])] = c["text"]  # bản sau ghi đè bản trước
    return out


async def collect(rows: list[dict], pipeline: ChatbotRAGPipeline) -> list[dict]:
    samples = []
    texts = clause_texts()
    for r in rows:
        expected = re.findall(r"(DEMO_POLICY_\d+):([A-Z0-9_]+)", r["expected_policy_clause"])
        ref = " ".join(texts[k] for k in expected if k in texts)
        if not ref:
            continue  # câu không có clause kỳ vọng thì không có ground truth
        res = await pipeline.answer_query(ChatbotQueryRequest(message=r["query"]))
        samples.append({
            "user_input": r["query"],
            "response": TAG.sub("", res.answer),  # tag trích dẫn là metadata, không phải claim
            "retrieved_contexts": [c.text for c in res.citations],
            "reference": ref,  # nội dung clause kỳ vọng, dùng cho context recall
            "_hit": any((c.policy_id, c.clause_id) in expected for c in res.citations),
        })
        print(f"[{r['id']}] ctx={len(res.citations)} grounded={res.has_grounding}")
    return samples


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--samples", default="", help="Bỏ qua bước thu thập, chấm lại từ file samples đã lưu")
    ap.add_argument("--out", default="data/ragas_report.json")
    args = ap.parse_args()

    s = get_settings()
    if not s.deepseek_api_key:
        sys.exit("Cần DEEPSEEK_API_KEY trong .env để làm judge cho RAGAS.")

    rows = [json.loads(line) for line in QUERIES.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [r for r in rows if r["type"] in ("single", "compound")][args.offset : args.offset + args.limit]

    if args.samples:
        samples = json.loads(Path(args.samples).read_text(encoding="utf-8"))
    else:
        samples = asyncio.run(collect(rows, ChatbotRAGPipeline(settings=s)))
        # Lưu trước khi chấm: nếu bước RAGAS treo hoặc lỗi thì không phải thu thập lại
        Path(args.out + ".samples.json").write_text(json.dumps(samples, ensure_ascii=False, indent=2), encoding="utf-8")
    # câu bị từ chối/không có context thì RAGAS không chấm được
    scored = [x for x in samples if x["retrieved_contexts"]]
    hit = sum(x["_hit"] for x in samples) / max(len(samples), 1)  # retrieval hit-rate, không cần LLM
    scored = [{k: v for k, v in x.items() if k != "_hit"} for x in scored]

    judge = LangchainLLMWrapper(ChatOpenAI(
        model=s.deepseek_model, api_key=s.deepseek_api_key, base_url=s.deepseek_base_url, temperature=0,
        timeout=60, max_retries=2,  # shortcut: lệnh gọi judge không có timeout nên có thể treo vô hạn; tăng nếu judge chậm
    ))
    result = evaluate(
        EvaluationDataset.from_list(scored),
        metrics=[Faithfulness(), LLMContextPrecisionWithoutReference(), LLMContextRecall()],
        llm=judge,
        run_config=RunConfig(timeout=120, max_retries=2),
    )
    df = result.to_pandas()
    summary = {k: float(v) for k, v in df.select_dtypes("number").mean().items()}
    summary["clause_hit_rate"] = hit
    summary["scored"], summary["total"] = len(scored), len(samples)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    Path(args.out).write_text(
        json.dumps({"summary": summary, "rows": df.to_dict("records")}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
