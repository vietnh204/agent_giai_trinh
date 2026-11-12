import json
import shutil
from pathlib import Path

from backend.baseline import assess_case
from backend.loaders import CaseAssembler

SRC = Path(__file__).resolve().parents[1] / "data" / "synthetic_100"


def test_appended_submission_overrides_explanation_and_evidence(tmp_path):
    data = tmp_path / "synthetic_100"
    shutil.copytree(SRC, data, ignore=shutil.ignore_patterns("evidence", "*.png"))
    shutil.copy(SRC / "evidence" / "manifest.jsonl", (data / "evidence").mkdir() or data / "evidence" / "manifest.jsonl")
    ev = data / "evidence"
    (ev / "EV_new.png").write_bytes(b"x")
    with open(ev / "manifest.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "evidence_id": "EV_new", "case_id": "DEMO_C001", "uploader_role": "DRIVER", "mime_type": "image/png",
            "size_bytes": 1, "sha256": "0", "storage_ref": "EV_new.png", "uploaded_at": "2026-01-01T00:00:00Z",
            "claimed_captured_at": None, "synthetic": False}) + "\n")
    with open(data / "explanations.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({
        "case_id": "DEMO_C001", "explanation_id": "EXP_new", "version": 99,
        "submitted_at": "2026-01-01T00:00:00Z", "text": "Giải trình mới", "evidence_ids": ["EV_new"]}) + "\n")

    case = CaseAssembler(data_dir=data).load_case("DEMO_C001")
    assert case["explanation"]["text"] == "Giải trình mới"
    assert case["evidence"][0]["file_path"] == (ev / "EV_new.png").resolve()
    assert assess_case(tmp_path, "DEMO_C001", data_dir_name=str(data))["case_id"] == "DEMO_C001"
