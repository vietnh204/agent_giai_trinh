"""Gán chiều (stance) cho 75 điều khoản quy chế: FAVORS_DRIVER / AGAINST_DRIVER / NEUTRAL.

FAVORS_DRIVER: điều khoản cho phép, miễn trừ hoặc đặt ngưỡng bảo vệ tài xế (có điều kiện được thỏa thì giải trình được chấp nhận).
AGAINST_DRIVER: điều khoản đặt yêu cầu/cấm đoán mà vi phạm sẽ làm lời giải trình không được chấp nhận, hoặc nêu dấu hiệu nghi ngờ.
NEUTRAL: quy trình, quyền nộp, lưu vết, phê duyệt của chuyên viên; không nghiêng về bên nào.

Ghi vào data/synthetic_100/policies/metadata.jsonl, data/test/policies/metadata.jsonl và cột policy_config.stance trong DB.
Chạy lại là no-op. Dùng: python scripts/set_policy_stance.py
"""
import json
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sqlalchemy.engine import make_url  # noqa: E402

from backend.config import get_settings  # noqa: E402
from backend.db import init_db  # noqa: E402

F, A, N = "FAVORS_DRIVER", "AGAINST_DRIVER", "NEUTRAL"
STANCE = {
    "R1": N, "R2": N, "R3": F, "OLD": N,
    "DEPOT_01": A, "DEPOT_02": A, "DEPOT_03": A,
    "MAINT_01": A, "MAINT_02": F, "MAINT_03": A,
    "REST_01": A, "REST_02": A, "REST_03": A,
    "ROUTE_01": F, "ROUTE_02": A, "ROUTE_03": A,
    "GEOFENCE_01": A, "GEOFENCE_02": A, "GEOFENCE_03": A,
    "FUEL_01": A, "FUEL_02": A, "FUEL_03": N,
    "CHARGE_01": A, "CHARGE_02": N,
    "CUST_01": A, "CUST_02": A,
    "DISPATCH_01": F, "DISPATCH_02": A,
    "BREAKDOWN_01": F, "BREAKDOWN_02": A,
    "EMERGENCY_01": F, "EMERGENCY_02": A,
    "DELIVERY_01": A, "DELIVERY_02": F,
    "EVID_01": N, "EVID_02": A,
    "IMG_01": N, "IMG_02": A,
    "GPS_01": F, "GPS_02": A,
    "INVEST_01": N, "INVEST_02": N,
    "ESCALATE_01": N, "ESCALATE_02": A,
    "RISK_01": F, "RISK_02": A,
    "FRAUD_01": F, "FAKE_02": F,
    "DEPOT_04": A, "DEPOT_05": A, "DEPOT_06": A, "DEPOT_07": A,
    "ASSET_01": A, "ASSET_02": A,
    "SPOOF_01": A, "SPOOF_02": A,
    "GUIDE_01": N, "GUIDE_02": N, "GUIDE_03": F, "GUIDE_04": A,
    "DOC_01": A, "DOC_02": F, "DOC_03": A,
    "SHIFT_01": F, "SHIFT_02": A, "SHIFT_03": A,
    "CANCEL_01": F, "CANCEL_02": F, "CANCEL_03": F,
    "PRIV_01": A, "PRIV_02": A, "PRIV_03": N,
    "LOG_01": N, "LOG_02": F, "LOG_03": N,
}
DATA_FILES = [ROOT / "data" / "synthetic_100" / "policies" / "metadata.jsonl", ROOT / "data" / "test" / "policies" / "metadata.jsonl"]


def main() -> None:
    settings = get_settings()
    rows = [json.loads(l) for l in DATA_FILES[1].read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = [r["clause_id"] for r in rows]
    assert len(set(ids)) == len(ids) == len(STANCE) == 75, "mỗi clause_id phải có đúng một chiều"
    assert set(ids) == set(STANCE), set(ids) ^ set(STANCE)

    init_db()  # thêm cột stance vào policy_config nếu bảng đã có
    db = Path(make_url(settings.database_url).database)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    shutil.copy2(db, db.with_name(f"{db.name}.bak-before-stance-{stamp}"))
    con = sqlite3.connect(db)
    with con:
        for cid, st in STANCE.items():
            con.execute("update policy_config set stance=? where clause_id=?", (st, cid))
    changed = con.execute("select count(*) from policy_config where stance is not null").fetchone()[0]
    con.close()

    for path in DATA_FILES:
        out = []
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            r["stance"] = STANCE[r["clause_id"]]
            out.append(json.dumps(r, ensure_ascii=False))
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"đã gán chiều cho {len(STANCE)} điều khoản; DB có {changed} dòng policy_config có stance")


if __name__ == "__main__":
    main()
