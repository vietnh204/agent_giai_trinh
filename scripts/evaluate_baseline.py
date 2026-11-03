import json
import sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.baseline import assess_case, applicable_policies, read_jsonl, data_dir

if __name__ == "__main__":
    data = data_dir(ROOT)
    gold = read_jsonl(data / "gold_labels.jsonl")
    confusion = Counter()
    for row in gold:
        prediction = assess_case(ROOT, row["case_id"])["assessment"]
        confusion[(row["label"], prediction)] += 1
    passed = 0
    questions = read_jsonl(data / "rag_eval.jsonl")
    for q in questions:
        matches = applicable_policies(ROOT, q["scope"], q["question"])
        got = {x["source_ref"] for x in matches}
        expected = set(q["expected_source_refs"])
        if (expected and got.intersection(expected)) or (not expected and not got):
            passed += 1
    print(json.dumps({
        "mode": "SYNTHETIC_RULE_BASELINE",
        "case_count": len(gold),
        "confusion": [{"gold": a, "predicted": b, "count": n} for (a,b),n in sorted(confusion.items())],
        "rag_fixture_checks_passed": passed, "rag_fixture_checks_total": len(questions),
        "warning": "Synthetic consistency only. Not independent AI accuracy, production RAG quality or the 100-case acceptance test."
    }, ensure_ascii=True, indent=2))
