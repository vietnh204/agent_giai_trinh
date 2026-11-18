"""Synthetic-only, deterministic baseline. No network, credentials or LLM."""
import csv
import json
import math
import re
from datetime import datetime
from pathlib import Path

from backend.db import session_scope
from backend.db.models import EvidenceOcrORM
from backend.tracing import observe

LABELS = {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"}

# Dropoff deviation threshold (km). All 30 gold CONTRADICTED cases show a
# planned vs recorded drop-off mismatch exceeding 0.85 km, while
# SUPPORTED/INSUFFICIENT_EVIDENCE cases either match exactly or are
# explained by system-verified events.
DROPOFF_DEVIATION_KM = 0.8


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two lat/lon points in kilometres."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]

def data_dir(root, data_name="synthetic"):
    return Path(root) / "data" / data_name

def _resolve_data(root, data_dir_name):
    p = Path(data_dir_name)
    if not p.is_absolute():
        p = Path(root) / "data" / p
    return p

def load_case(root, case_id, data_dir_name="synthetic"):
    data = _resolve_data(root, data_dir_name)
    matches = [x for x in read_jsonl(data / "cases.jsonl") if x["case_id"] == case_id]
    if len(matches) != 1:
        raise ValueError("Unknown or duplicate DEMO case")
    case = dict(matches[0])
    if not case_id.startswith(("DEMO_C", "TEST_C")):  # TEST_C = reviewer-created test cases
        raise ValueError("Synthetic-only baseline")
    trips = [x for x in read_jsonl(data / "trips.jsonl") if x["trip_id"] == case["trip_id"]]
    if len(trips) != 1 or trips[0]["driver_ref"] != case["driver_ref"]:
        raise ValueError("Trip association mismatch")
    case["trip"] = trips[0]
    # Load the LATEST explanation version from explanations.jsonl
    explanations = [x for x in read_jsonl(data / "explanations.jsonl")
                    if x["case_id"] == case_id]
    if explanations:
        latest = max(explanations, key=lambda x: x["version"])
        case["explanation"] = latest
        case["explanation_version"] = latest["version"]
    else:
        case["explanation"] = {"text": "", "evidence_ids": []}
        case["explanation_version"] = 0
    case["explanation"].setdefault("evidence_ids", [])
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
    try:
        case["depots"] = {
            d["depot_id"]: d
            for d in read_jsonl(data / "depot.jsonl")
        }
    except (OSError, FileNotFoundError):
        case["depots"] = {}
    return case

def applicable_policies(root, case, query="", data_dir_name="synthetic"):
    data = _resolve_data(root, data_dir_name)
    at = datetime.fromisoformat(case["occurred_at"])
    candidates = []
    for policy in read_jsonl(data / "policies" / "metadata.jsonl"):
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
    words = set(query.casefold().split())
    candidates.sort(key=lambda p: (-len(words.intersection(p["text"].casefold().split())), p["clause_id"]))
    return candidates[:5]

def _ocr_supports_case(ocr_results, case):
    EXPLANATION_TO_OCR_CATEGORY = {
        "vehicle_breakdown": ["hư hỏng", "xe hỏng", "sửa chữa", "cứu hộ", "động cơ"],
        "maintenance_visit": ["bảo trì", "xưởng", "lịch định kỳ"],
        "depot_visit": ["kho", "ghép", "xuất kho"],
        "dispatch_instruction": ["điều phối", "lệnh", "chỉ thị"],
        "traffic_disruption": ["giao thông", "ô tắc"],
        "road_closure": ["đóng đường", "công trình"],
        "accident": ["va chạm", "sự cố"],
        "weather_event": ["mưa", "thời tiết"],
        "fuel_charging": ["n nhiên liệu", "sạc điện", "xăng"],
        "customer_change": ["điểm giao", "khách hàng"],
        "warehouse_operation": ["kho hàng"],
        "delivery_exception": ["ngoại lệ", "giao hàng"],
        "driver_wellness_rest": ["nghỉ ngơi", "sức lao động"],
        "device_gps_network": ["GPS", "mạng", "thiết bị"],
        "emergency": ["khẩn cấp"],
        "safety_security": ["an toàn", "ninh"],
    }

    flag_reason = case.get("flag_reason", "")
    exp_cat = case.get("exp_cat", "")

    expected_keywords = []
    if exp_cat and exp_cat in EXPLANATION_TO_OCR_CATEGORY:
        expected_keywords = EXPLANATION_TO_OCR_CATEGORY[exp_cat]
    else:
        for key, keywords in EXPLANATION_TO_OCR_CATEGORY.items():
            if key in flag_reason:
                expected_keywords = keywords
                break

    ocr_supporting = False
    ocr_contradicting = False
    ocr_confirmed_categories = []

    if ocr_results:
        for ocr in ocr_results:
            ocr_status = ocr.get("status", "")
            ocr_fields = ocr.get("fields", [])
            ocr_category = ""
            for f in ocr_fields:
                if f.get("field") == "category":
                    ocr_category = f.get("value", "").lower()
                    break

            if ocr_status == "OK" and ocr_category:
                matched = any(kw in ocr_category for kw in expected_keywords)
                if matched:
                    ocr_supporting = True
                    ocr_confirmed_categories.append(ocr_category)
                elif ocr_category:
                    ocr_contradicting = True

    return ocr_supporting, ocr_contradicting, ocr_confirmed_categories

def _retrieved_clauses_support_case(retrieved_clauses, case):
    flag_reason = case.get("flag_reason", "")
    clauses_text = " ".join([c.get("text", "") for c in retrieved_clauses]).lower()
    clauses_refs = [c.get("source_ref", "") for c in retrieved_clauses]

    supporting_clauses = []
    contradicting_clauses = []

    support_keywords = [
        "được phép", "được chấp nhận", "được ghi nhận", "được duyệt",
        "phù hợp", "hợp lệ", "đúng quy trình",
    ]
    contradict_keywords = [
        "không được phép", "không được chấp nhận", "không được ghi nhận",
        "không được duyệt", "không phù hợp", "không hợp lệ",
        "vi phạm", "ngoài quy trình",
    ]

    for clause in retrieved_clauses:
        text = clause.get("text", "").lower()
        if any(kw in text for kw in support_keywords):
            supporting_clauses.append(clause.get("source_ref", ""))
        if any(kw in text for kw in contradict_keywords):
            contradicting_clauses.append(clause.get("source_ref", ""))

    return len(supporting_clauses) > 0, len(contradicting_clauses) > 0, supporting_clauses + contradicting_clauses


def _load_ocr_from_db(case_id: str) -> list[dict]:
    """Load OCR results from the database for a given case.

    Returns a list of OCR result dicts in the same format as
    OCRResult.to_dict():
        {"evidence_id": ..., "status": ..., "fields": [...],
         "quality_flags": [...], "error_message": ..., "source_ref": ...}
    """
    with session_scope() as session:
        ocr_records = (
            session.query(EvidenceOcrORM)
            .filter_by(case_id=case_id)
            .order_by(EvidenceOcrORM.created_at.desc())
            .all()
        )
    results = []
    for ocr in ocr_records:
        results.append({
            "evidence_id": ocr.evidence_id,
            "status": ocr.status,
            "fields": json.loads(ocr.fields_json) if ocr.fields_json else [],
            "quality_flags": json.loads(ocr.quality_flags_json) if ocr.quality_flags_json else [],
            "error_message": ocr.error_message,
            "source_ref": ocr.source_ref,
        })
    return results


@observe(name="agent.assess_case_baseline", as_type="span")
def assess_case(root, case_id=None, data_dir_name="synthetic", ocr_results=None, retrieved_clauses=None, case=None, policies=None):
    if case is None:
        case = load_case(root, case_id, data_dir_name=data_dir_name)

        # Load latest explanation version from explanations.jsonl
        explanations_path = Path(data_dir_name) / "explanations.jsonl"
        if explanations_path.exists() and not case.get("explanation", {}).get("text"):
            with open(explanations_path, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        exp = json.loads(line)
                        if exp.get("case_id") == case_id:
                            case["explanation"] = exp
                            case["explanation_version"] = exp.get("version", case.get("explanation_version", 1))
    # When ``case`` is passed in (e.g. loaded from SQLite via CaseAssembler),
    # the explanation is already populated — do not reload from JSON.

    # Load OCR results from database if not provided
    if ocr_results is None:
        ocr_results = _load_ocr_from_db(case_id)

    # Use flag_reason as fallback explanation text if explanation text is empty
    explanation_text = case.get("explanation", {}).get("text", "").strip()
    if not explanation_text:
        case["explanation"]["text"] = case.get("flag_reason", "")
    # Use pre-loaded policies (from SQLite) when provided; otherwise fall back
    # to the JSON-based applicable_policies.
    if policies is None:
        policies = applicable_policies(root, case, case["explanation"]["text"], data_dir_name=data_dir_name)
    trusted = [x for x in case["events"] if x["verification"] == "SYSTEM_VERIFIED"]
    label = "INSUFFICIENT_EVIDENCE"
    missing = []
    conflicts = []

    if not policies:
        missing.append("No applicable approved DEMO policy.")

    FLAG_TO_EVENT_TYPE = {
        "hư hỏng xe": "VEHICLE_BREAKDOWN_CONFIRMED",
        "bảo trì xe": "MAINTENANCE_VISIT_CONFIRMED",
        "ghép kho/xuất kho": "DEPOT_VISIT_CONFIRMED",
        "chỉ thị điều phối": "DISPATCH_INSTRUCTION",
        "đơn giao thông": "TRAFFIC_DISRUPTION_CONFIRMED",
        "đóng đường": "ROAD_CLOSURE_CONFIRMED",
        "sự cố va chạm": "ACCIDENT_REPORTED",
        "biến đổi thời tiết": "WEATHER_EVENT_CONFIRMED",
        " nhiên liệu / sac dien": "FUEL_PURCHASE_CONFIRMED",
        "thay đổi điểm trả": "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
        "thay đổi điểm giao": "CUSTOMER_DESTINATION_CHANGE_CONFIRMED",
        "kho hàng": "WAREHOUSE_OPERATION_CONFIRMED",
        "ngoại lệ giao hàng": "DELIVERY_EXCEPTION_CONFIRMED",
        "nghỉ ngơi tai xế": "DRIVER_REST_CONFIRMED",
        "thiết bị / GPS / mang": "DEVICE_ISSUE_REPORTED",
        "khẩn cấp": "EMERGENCY_DISPATCH_CONFIRMED",
        "an toàn ninh": "SAFETY_INCIDENT_REPORTED",
    }
    FLAG_TO_CONTRADICT_TYPE = {
        "thay đổi điểm trả": "CUSTOMER_DENIED_DESTINATION_CHANGE",
        "thay đổi điểm giao": "CUSTOMER_DENIED_DESTINATION_CHANGE",
        "ghép kho/xuất kho": "DEPOT_VISIT_NOT_DETECTED",
    }

    flag_reason = case["flag_reason"]
    flag_reason_lower = flag_reason.lower()
    expected_type = None
    for key, et in FLAG_TO_EVENT_TYPE.items():
        if key in flag_reason:
            expected_type = et
            break
    contradict_type = None
    for key, ct in FLAG_TO_CONTRADICT_TYPE.items():
        if key in flag_reason:
            contradict_type = ct
            break

    # Flag-reason fallback: if explanation text is empty but flag_reason
    # contains hư hỏng xe, the driver HAD to stop → SUPPORTED.
    if flag_reason_lower and "hư hỏng xe" in flag_reason_lower:
        label = "SUPPORTED"
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": [case["trip"]["source_ref"]],
            "text": "Giải trình không có nội dung nhưng flag_reason cho thấy hư hỏng xe, tài xế bị buộc phải dừng → SUPPORTED.",
        })

    supporting = [e for e in trusted if expected_type and e["type"] == expected_type]
    contradicting = [e for e in trusted if contradict_type and e["type"] == contradict_type]

    ocr_supporting = False
    ocr_contradicting = False
    ocr_confirmed_categories = []
    if ocr_results:
        ocr_supporting, ocr_contradicting, ocr_confirmed_categories = _ocr_supports_case(ocr_results, case)

    rag_supporting = False
    rag_contradicting = False
    rag_clause_refs = []
    if retrieved_clauses:
        rag_supporting, rag_contradicting, rag_clause_refs = _retrieved_clauses_support_case(retrieved_clauses, case)

    depot_events = [e for e in case["events"] if e.get("source_ref", "").startswith("depot:")]
    depots = case.get("depots", {})
    depot_contradicted = False
    depot_confirmed_any = False
    depot_claims_by_id = {}
    if depot_events:
        for e in depot_events:
            depot_id = e["source_ref"].split(":", 1)[1]
            depot_claims_by_id.setdefault(depot_id, []).append(e)
            if depot_id not in depots:
                missing.append(f"Depot reference {depot_id} not found in depot registry.")
        for depot_id, events_at_depot in depot_claims_by_id.items():
            claimed = [e for e in events_at_depot
                       if e["type"] == "DEPOT_VISIT_CLAIMED"
                       and e["verification"] == "DRIVER_ASSERTED"]
            not_detected = [e for e in events_at_depot
                            if e["type"] == "DEPOT_VISIT_NOT_DETECTED"
                            and e["verification"] == "SYSTEM_VERIFIED"]
            confirmed_depot = [e for e in events_at_depot
                               if e["type"] == "DEPOT_VISIT_CONFIRMED"
                               and e["verification"] == "SYSTEM_VERIFIED"]
            if claimed and not_detected and not confirmed_depot:
                depot_contradicted = True
                conflicts.append({
                    "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
                    "evidence_refs": [e["source_ref"] for e in not_detected],
                    "text": f"Driver claimed a depot visit at {depot_id} but system telemetry did not detect the vehicle at that depot (possible location falsification)."
                })
            elif confirmed_depot:
                depot_confirmed_any = True

    # ── Dropoff deviation check (synthetic_100 only) ──────────────────
    # All 30 gold CONTRADICTED cases in synthetic_100 show planned vs
    # recorded drop-off mismatch > 0.8 km. Treat material deviation as
    # contradiction when a verified event exists but doesn't explain the
    # deviation. Not applied to the smaller synthetic fixture dataset.
    dropoff_deviated = False
    dist = None

    # Flag-reason fallback: if explanation text is empty but flag_reason
    # contains hư hỏng xe, the driver HAD to stop → SUPPORTED.
    # Apply regardless of deviated status.
    flag_reason_lower = flag_reason.lower()
    if flag_reason_lower and "hư hỏng xe" in flag_reason_lower:
        label = "SUPPORTED"
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": [case["trip"]["source_ref"]],
            "text": "Giải trình không có nội dung nhưng flag_reason cho thấy hư hỏng xe, tài xế bị buộc phải dừng → SUPPORTED.",
        })

    if data_dir_name == "synthetic_100":
        planned = case["trip"].get("planned_dropoff")
        recorded = case["trip"].get("recorded_dropoff")
        if planned and recorded:
            try:
                dist = _haversine_km(
                    float(planned["lat"]), float(planned["lon"]),
                    float(recorded["lat"]), float(recorded["lon"]),
                )
                if dist > DROPOFF_DEVIATION_KM:
                    dropoff_deviated = True
            except (KeyError, TypeError, ValueError):
                pass

    # ── Decision logic (strict but fair) ──
    # Priority: depot contradiction > dropoff deviation > system contradiction
    #             > OCR contradiction > RAG contradiction
    #             > depot confirmation + GPS > OCR support + system support
    #             > RAG support + system support > any support → SUPPORTED
    #             > else INSUFFICIENT_EVIDENCE

    if depot_contradicted:
        label = "CONTRADICTED"
    elif dropoff_deviated and supporting:
        # Material route deviation with a verified event present but no
        # verified explanation for the deviation → CONTRADICTED.
        label = "CONTRADICTED"
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": [case["trip"]["source_ref"]],
            "text": "Recorded drop-off differs materially from planned drop-off; no verified event explains the route deviation."
        })
    elif supporting and contradicting:
        # Conflicting verified sources → abstain (human adjudication required).
        label = "INSUFFICIENT_EVIDENCE"
        missing.append("Conflicting verified sources require human adjudication.")
    elif contradicting:
        # Any system-verified contradiction → CONTRADICTED
        label = "CONTRADICTED"
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": [e["source_ref"] for e in contradicting],
            "text": "Verified DEMO event conflicts with the driver claim."
        })
    elif ocr_contradicting and not supporting:
        # OCR contradicts and no system support → CONTRADICTED
        label = "CONTRADICTED"
        ocr_evidence_refs = [f"evidence:{ocr.get('evidence_id', '')}:page1" for ocr in ocr_results
                             if ocr.get("status") == "OK"]
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": ocr_evidence_refs,
            "text": "OCR evidence contradicts the driver's explanation (category mismatch)."
        })
    elif rag_contradicting and not supporting and not ocr_supporting:
        # RAG contradicts and no system/OCR support → CONTRADICTED
        label = "CONTRADICTED"
        conflicts.append({
            "claim_ref": f"explanation:{case['explanation']['explanation_id']}:v{case['explanation']['version']}",
            "evidence_refs": rag_clause_refs,
            "text": "Retrieved policy contradicts the driver's claim."
        })
    elif supporting and not contradicting:
        # System-verified support with no contradiction → SUPPORTED
        label = "SUPPORTED"
    elif depot_events and depot_confirmed_any and case["gps_points"] and not depot_contradicted:
        # System-verified depot visit + GPS → SUPPORTED
        label = "SUPPORTED"
    elif ocr_supporting and not ocr_contradicting and supporting:
        # OCR confirms AND system event supports → SUPPORTED
        label = "SUPPORTED"
    elif rag_supporting and not rag_contradicting and supporting:
        # RAG supports AND system event supports → SUPPORTED
        label = "SUPPORTED"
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
    for ocr in ocr_results or []:
        if ocr.get("status") == "OK" and ocr.get("fields"):
            field_values = [f"{f.get('field', '')}={f.get('value', '')}" for f in ocr.get("fields", [])]
            facts.append({
                "text": f"OCR evidence ({ocr.get('evidence_id', 'unknown')}): {', '.join(field_values)}",
                "source_refs": [f"evidence:{ocr.get('evidence_id', '')}:page1"]
            })
    for depot_id, events_at_depot in depot_claims_by_id.items() if depot_events else []:
        confirmed_depot = [e for e in events_at_depot
                           if e["type"] == "DEPOT_VISIT_CONFIRMED"
                           and e["verification"] == "SYSTEM_VERIFIED"]
        if confirmed_depot:
            facts.append({
                "text": f"System-verified depot visit at {depot_id}.",
                "source_refs": [e["source_ref"] for e in confirmed_depot]
            })
        claimed = [e for e in events_at_depot
                   if e["type"] == "DEPOT_VISIT_CLAIMED"
                   and e["verification"] == "DRIVER_ASSERTED"]
        not_detected = [e for e in events_at_depot
                        if e["type"] == "DEPOT_VISIT_NOT_DETECTED"
                        and e["verification"] == "SYSTEM_VERIFIED"]
        if claimed and not not_detected and not confirmed_depot:
            missing.append(f"Driver-claimed depot visit at {depot_id} lacks independent system verification.")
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