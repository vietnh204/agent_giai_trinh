"""Check package integrity and normalized input links; not a full JSON Schema engine."""
import hashlib
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.baseline import load_case, read_jsonl, data_dir

def verify(root=ROOT):
    data = data_dir(root)
    cases = read_jsonl(data / "cases.jsonl")
    ids = [x["case_id"] for x in cases]
    assert len(ids) == len(set(ids)) == 15, "Expected 15 unique synthetic cases"
    labels = read_jsonl(data / "gold_labels.jsonl")
    assert {x["case_id"] for x in labels} == set(ids)
    assert all(x["label"] in {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"} for x in labels)
    splits = json.loads((data / "case_splits.json").read_text(encoding="utf-8"))
    all_split = [x for values in splits.values() for x in values]
    assert len(all_split) == len(set(all_split)) and set(all_split) == set(ids)
    for case_id in ids:
        case = load_case(root, case_id)
        assert case["case_version"] >= 1 and isinstance(case["explanation"]["text"], str)
    base = (data / "evidence").resolve()
    for item in read_jsonl(base / "manifest.jsonl"):
        path = (base / item["storage_ref"]).resolve()
        assert path.is_relative_to(base) and path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]
    for file in (root / "schemas").glob("*.json"):
        json.loads(file.read_text(encoding="utf-8"))
    contract = json.loads((root / "docs" / "openapi.json").read_text(encoding="utf-8"))
    assert contract["openapi"] == "3.1.0"
    # The source .docx is intentionally Git-ignored, so a fresh clone may not have it.
    # Validate it only when the optional source document is present.
    source_doc = root / "docs" / "Huong_dan_mentee_AI_tham_dinh_giai_trinh_tai_xe.docx"
    if source_doc.is_file():
        assert source_doc.stat().st_size > 0
    return len(cases)

if __name__ == "__main__":
    try:
        count = verify()
        print(f"PASS: {count} synthetic cases, relationships, evidence hashes, split membership and contract JSON.")
        print("This checker is not a complete JSON Schema validator and does not certify real-world model quality.")
    except (AssertionError, ValueError, OSError, KeyError) as exc:
        print(f"FAIL: {type(exc).__name__}. Check input relationships and files.", file=sys.stderr)
        raise SystemExit(1)
