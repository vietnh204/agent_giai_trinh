import json, sys, math
from pathlib import Path
sys.path.insert(0, '.')
from backend.baseline import load_case, applicable_policies, _haversine_km, assess_case
from backend.config import get_settings
from backend.judge.adapter import build_judge_adapter
from backend.judge.mock_adapter import build_mock_judge_adapter
from backend.ocr import build_adapter
from backend.db.repository import CaseRepository
from schemas.judge import JudgeRequest
from backend.db.models import EvidenceOcrORM
from backend.db import session_scope

ROOT = Path('.')
data_dir_name = 'test'
data_dir = Path(f'data/{data_dir_name}')
settings = get_settings()
judge_adapter = build_mock_judge_adapter(settings=settings, data_dir=data_dir)
ocr_adapter = build_adapter('mock', settings=settings, data_dir=data_dir)

cases = []
with open(f'data/{data_dir_name}/cases.jsonl') as f:
    for line in f:
        if line.strip():
            cases.append(json.loads(line)['case_id'])

gold = {}
with open(f'data/{data_dir_name}/gold_labels.jsonl') as f:
    for line in f:
        if line.strip():
            g = json.loads(line)
            gold[g['case_id']] = g['label']

all_explanations = {}
with open(f'data/{data_dir_name}/explanations.jsonl') as f:
    for line in f:
        if line.strip():
            e = json.loads(line)
            all_explanations.setdefault(e['case_id'], []).append(e)

print(f'Benchmark on {len(cases)} test cases (OCR read from DB, latest explanation)\n')
print(f'{"Case":<20} {"Gold":<22} {"Baseline":<22} {"Judge":<22} {"B_Match":<8} {"J_Match":<8}')
print('-'*110)

base_correct = 0
judge_correct = 0
total = 0

for cid in sorted(cases):
    try:
        case = load_case(ROOT, cid, data_dir_name=data_dir_name)
        expls = all_explanations.get(cid, [])
        if expls:
            latest = max(expls, key=lambda x: x['version'])
            case['explanation'] = latest
            case['explanation_version'] = latest['version']
    except Exception as e:
        print(f'{cid:<20} load_case ERROR: {e}')
        total += 1
        continue

    # Run OCR and save to DB
    try:
        repo = CaseRepository()
        ocr_results = []
        evidence_dir = data_dir / 'evidence'
        manifest_path = evidence_dir / 'manifest.jsonl'
        if manifest_path.exists():
            with open(manifest_path) as f:
                for line in f:
                    if line.strip():
                        item = json.loads(line)
                        if item.get('case_id') == cid:
                            file_path = evidence_dir / item['storage_ref']
                            if file_path.is_file():
                                ocr_result = ocr_adapter.extract(item['evidence_id'], file_path)
                                ocr_dict = ocr_result.to_dict()
                                ocr_results.append(ocr_dict)
                                repo.create_ocr_result({
                                    'evidence_id': ocr_result.evidence_id,
                                    'case_id': cid,
                                    'status': ocr_result.status,
                                    'fields_json': json.dumps(ocr_dict.get('fields', []), ensure_ascii=False),
                                    'quality_flags_json': json.dumps(ocr_dict.get('quality_flags', []), ensure_ascii=False),
                                    'error_message': ocr_result.error_message,
                                    'source_ref': ocr_result.source_ref,
                                })
    except Exception as e:
        ocr_results = []

    # Baseline assessment - load OCR from DB
    try:
        from backend.db.models import EvidenceOcrORM
        with session_scope() as session:
            ocr_records = (
                session.query(EvidenceOcrORM)
                .filter_by(case_id=cid)
                .order_by(EvidenceOcrORM.created_at.desc())
                .all()
            )
        ocr_results_from_db = []
        for ocr in ocr_records:
            ocr_results_from_db.append({
                'evidence_id': ocr.evidence_id,
                'status': ocr.status,
                'fields': json.loads(ocr.fields_json) if ocr.fields_json else [],
                'quality_flags': json.loads(ocr.quality_flags_json) if ocr.quality_flags_json else [],
                'error_message': ocr.error_message,
                'source_ref': ocr.source_ref,
            })
        
        baseline_result = assess_case(ROOT, cid, data_dir_name=data_dir_name, ocr_results=ocr_results_from_db, case=case)
        baseline_label = baseline_result['assessment']
    except Exception as e:
        baseline_label = f'ERROR: {e}'

    # Judge assessment - reads OCR from DB
    try:
        judge_req = JudgeRequest(
            case_id=cid,
            case_version=case.get('case_version', 1),
            explanation_text=case.get('explanation', {}).get('text', ''),
            explanation_evidence_ids=case.get('explanation', {}).get('evidence_ids', []),
            ocr_results=ocr_results_from_db,
            retrieved_clauses=[],
            evidence_image_paths=[],
            system_events=case.get('events', []),
            trip_planned_dropoff=case.get('trip', {}).get('planned_dropoff'),
            trip_recorded_dropoff=case.get('trip', {}).get('recorded_dropoff'),
        )
        judge_req._flag_reason = case.get('flag_reason', '')
        judge_resp = judge_adapter.evaluate(judge_req)
        judge_label = judge_resp.suggestion.suggested_outcome.value if judge_resp.suggestion and judge_resp.suggestion.suggested_outcome else 'ERROR'
        judge_conf = judge_resp.suggestion.confidence if judge_resp.suggestion else None
    except Exception as e:
        judge_label = f'ERROR: {str(e)[:30]}'

    true_label = gold.get(cid, 'UNKNOWN')
    b_match = '✓' if baseline_label == true_label else '✗'
    j_match = '✓' if judge_label == true_label else '✗'
    if b_match == '✓': base_correct += 1
    if j_match == '✓': judge_correct += 1
    total += 1
    
    bl = str(baseline_label)[:20]
    jl = str(judge_label)[:20]
    print(f'{cid:<20} {true_label:<22} {bl:<22} {jl:<22} {b_match:<8} {j_match:<8}')

print('-'*110)
print(f'Baseline accuracy: {base_correct}/{total} = {base_correct/total*100:.1f}%')
print(f'Judge accuracy:    {judge_correct}/{total} = {judge_correct/total*100:.1f}%')