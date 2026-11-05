"""Validate synthetic_100 (incl. depot.jsonl) against schemas and cross-refs."""
import csv
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_DIR = ROOT / "schemas"
DATA = Path(__file__).resolve().parent
errors = []


def load_jsonl(p):
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def validate_schema(name, records):
    schema_path = SCHEMA_DIR / f"{name}.schema.json"
    if not schema_path.exists():
        return
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    v = Draft202012Validator(schema, format_checker=FormatChecker())
    for i, r in enumerate(records):
        for err in v.iter_errors(r):
            errors.append(f"{name}[{i}]: {err.message}")


def check(cond, msg):
    if not cond:
        errors.append(msg)


cases = load_jsonl(DATA / "cases.jsonl")
trips = load_jsonl(DATA / "trips.jsonl")
events = load_jsonl(DATA / "events.jsonl")
expls = load_jsonl(DATA / "explanations.jsonl")
golds = load_jsonl(DATA / "gold_labels.jsonl")
manifest = load_jsonl(DATA / "evidence" / "manifest.jsonl")
ocr = load_jsonl(DATA / "evidence" / "expected_ocr.jsonl")
depots = load_jsonl(DATA / "depot.jsonl")

for nm, recs in [("case", cases), ("trip", trips), ("event", events), ("explanation", expls)]:
    validate_schema(nm, recs)

trip_by_id = {t["trip_id"]: t for t in trips}
evid_by_id = {m["evidence_id"]: m for m in manifest}
evid_ids = set(evid_by_id)
depot_ids = {d["depot_id"] for d in depots}

for c in cases:
    check(c["case_id"].startswith("DEMO_C"), f"case_id prefix {c['case_id']}")
    t = trip_by_id.get(c["trip_id"])
    check(t is not None, f"case {c['case_id']}: trip {c['trip_id']} missing")
    if t:
        check(t["driver_ref"] == c["driver_ref"], f"case {c['case_id']}: driver mismatch")
    gps_rows = [r for r in csv.DictReader(open(DATA / "gps.csv", encoding="utf-8")) if r["trip_id"] == c["trip_id"]]
    check((c["gps_availability"] == "MISSING") == (len(gps_rows) == 0),
          f"case {c['case_id']}: gps_availability vs rows")

for e in events:
    c = next((x for x in cases if x["case_id"] == e["case_id"]), None)
    check(c is not None, f"event {e['event_id']}: unknown case")
    if c:
        check(e["trip_id"] == c["trip_id"], f"event {e['event_id']}: trip mismatch")
    if e["source_ref"].startswith("depot:"):
        did = e["source_ref"].split(":")[1]
        check(did in depot_ids, f"event {e['event_id']}: unknown depot {did}")

for e in expls:
    check(len(e["evidence_ids"]) <= 5, f"explanation {e['explanation_id']}: >5 evidence")
    check(len(e["evidence_ids"]) == len(set(e["evidence_ids"])), f"explanation {e['explanation_id']}: dup evidence")
    for eid in e["evidence_ids"]:
        check(eid in evid_ids, f"explanation {e['explanation_id']}: evidence {eid} missing")
        m = evid_by_id.get(eid)
        if m:
            check(m["case_id"] == e["case_id"], f"evidence {eid}: case mismatch")

for m in manifest:
    p = (DATA / "evidence" / m["storage_ref"])
    check(p.is_file(), f"manifest {m['evidence_id']}: file missing")
    if p.is_file():
        data = p.read_bytes()
        check(hashlib.sha256(data).hexdigest() == m["sha256"], f"manifest {m['evidence_id']}: sha mismatch")
        check(m["size_bytes"] == len(data), f"manifest {m['evidence_id']}: size mismatch")

gold_ids = {g["case_id"] for g in golds}
case_ids = {c["case_id"] for c in cases}
check(gold_ids == case_ids, "gold labels case set mismatch")
for g in golds:
    check(g["label"] in {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"}, f"gold {g['case_id']}: bad label")

splits = json.loads((DATA / "case_splits.json").read_text(encoding="utf-8"))
all_split = [x for vals in splits.values() for x in vals]
check(len(all_split) == len(set(all_split)), "case_splits: duplicate ids")
check(set(all_split) == case_ids, "case_splits: id set mismatch")

for q in load_jsonl(DATA / "rag_eval.jsonl"):
    check(q["scope"]["tenant_id"] == "DEMO_TENANT", f"rag {q['question_id']}: tenant")
    check(q["scope"]["market"] == "VN", f"rag {q['question_id']}: market")

ocr_ids = {o["evidence_id"] for o in ocr}
check(ocr_ids == evid_ids, "ocr evidence set must match manifest")

print(f"Records: cases={len(cases)} trips={len(trips)} events={len(events)} explanations={len(expls)} "
      f"gold={len(golds)} manifest={len(manifest)} ocr={len(ocr)} depots={len(depots)}")
if errors:
    print(f"VALIDATION FAILED ({len(errors)} errors):")
    for e in errors[:60]:
        print(" -", e)
    sys.exit(1)
print("VALIDATION PASSED: schema conformance, depot refs, evidence hashes, and cross-references OK.")
