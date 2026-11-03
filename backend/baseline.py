"""Synthetic-only, deterministic baseline. No network, credentials or LLM."""
import csv
import json
from datetime import datetime
from pathlib import Path

LABELS = {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"}

def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]

def data_dir(root):
    return Path(root) / "data" / "synthetic"

def load_case(root, case_id):
    data = data_dir(root)
    matches = [x for x in read_jsonl(data / "cases.jsonl") if x["case_id"] == case_id]
    if len(matches) != 1:
        raise ValueError("Unknown or duplicate DEMO case")
    case = dict(matches[0])
    if not case_id.startswith("DEMO_C"):
        raise ValueError("Synthetic-only baseline")
    trips = [x for x in read_jsonl(data / "trips.jsonl") if x["trip_id"] == case["trip_id"]]
    if len(trips) != 1 or trips[0]["driver_ref"] != case["driver_ref"]:
        raise ValueError("Trip association mismatch")
    case["trip"] = trips[0]
    explanations = [x for x in read_jsonl(data / "explanations.jsonl")
                    if x["case_id"] == case_id and x["version"] == case["explanation_version"]]
    if len(explanations) != 1:
        raise ValueError("Explanation association mismatch")
    case["explanation"] = explanations[0]
    case["events"] = [x for x in read_jsonl(data / "events.jsonl")
                      if x["case_id"] == case_id and x["trip_id"] == case["trip_id"]]
    with (data / "gps.csv").open(encoding="utf-8", newline="") as stream:
        case["gps_points"] = [x for x in csv.DictReader(stream) if x["trip_id"] == case["trip_id"]]
    manifest = {x["evidence_id"]: x for x in read_jsonl(data / "evidence" / "manifest.jsonl")}
    case["evidence"] = []
    for evidence_id in case["explanation"]["evidence_ids"]:
        item = manifest.get(evidence_id)
        if item is None or item["case_id"] != case_id:
            raise ValueError("Cross-case evidence rejected")
        case["evidence"].append(item)
    return case

def applicable_policies(root, case, query=""):
    at = datetime.fromisoformat(case["occurred_at"])
    candidates = []
    for policy in read_jsonl(data_dir(root) / "policies" / "metadata.jsonl"):
        if policy["status"] != "APPROVED":
            continue
        if policy["tenant_id"] != case["tenant_id"] or policy["market"] != case["market"]:
            continue
        if case["use_case_code"] not in policy["use_case_codes"]:
            continue
        if datetime.fromisoformat(policy["effective_from"]) > at:
            continue
        end = policy["effective_to"]
        if end is not None and at >= datetime.fromisoformat(end):
            continue
        candidates.append(policy)
    # Deliberately simple keyword ranking, not vector retrieval or production RAG.
    words = set(query.casefold().split())
    candidates.sort(key=lambda p: (-len(words.intersection(p["text"].casefold().split())), p["clause_id"]))
    return candidates[:5]

def assess_case(root, case_id):
    case = load_case(root, case_id)
    policies = applicable_policies(root, case, case["explanation"]["text"])
    trusted = [x for x in case["events"] if x["verification"] == "SYSTEM_VERIFIED"]
    confirmed = [x for x in trusted if x["type"] == "CUSTOMER_DESTINATION_CHANGE_CONFIRMED"]
    denied = [x for x in trusted if x["type"] == "CUSTOMER_DENIED_DESTINATION_CHANGE"]
    label = "INSUFFICIENT_EVIDENCE"
    missing = []
    conflicts = []
    if not policies:
        missing.append("No applicable approved DEMO policy.")
    elif confirmed and not denied:
        label = "SUPPORTED"
    elif denied and not confirmed:
        label = "CONTRADICTED"
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": [x["source_ref"] for x in denied],
            "text": "Verified DEMO event conflicts with the driver claim."
        })
    elif confirmed and denied:
        missing.append("Conflicting verified sources require human adjudication.")
    else:
        missing.append("Independent verified evidence of the requested destination change.")
    facts = []
    planned = case["trip"].get("planned_dropoff")
    recorded = case["trip"].get("recorded_dropoff")
    if planned is not None and recorded is not None and planned != recorded:
        facts.append({"text": "Planned and recorded drop-off differ; this alone does not establish fraud.",
                      "source_refs": [case["trip"]["source_ref"]]})
    for event in trusted:
        facts.append({"text": event["type"], "source_refs": [event["source_ref"]]})
    if not case["gps_points"]:
        missing.append("GPS data is unavailable; absence is not proof of misconduct.")
    return {
        "case_id": case_id,
        "case_version": case["case_version"],
        "analysis_id": f"DEMO_A_{case_id}_v{case['case_version']}",
        "assessment": label,
        "facts": facts,
        "unverified_claims": [{
            "text": case["explanation"]["text"],
            "source_refs": [f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}"]
        }],
        "conflicts": conflicts,
        "missing_information": missing,
        "policy_refs": [{"policy_id": p["policy_id"], "version": p["version"],
                         "clause_id": p["clause_id"], "source_ref": p["source_ref"]} for p in policies],
        "draft": f"DEMO assessment: {label}. Human review is required; no sanction is applied.",
        "recommended_action": "REQUEST_MORE_INFORMATION" if label == "INSUFFICIENT_EVIDENCE" else "HUMAN_REVIEW",
        "human_approval_required": True,
        "mode": "SYNTHETIC_RULE_BASELINE"
    }
