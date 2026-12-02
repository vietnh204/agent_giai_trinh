"""Upload bằng chứng: gửi lại cùng tệp không tạo bản trùng; sai định dạng/hồ sơ đã đóng bị chặn."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from backend.api import app, assembler, settings
from backend.auth import hash_password, make_session_token
from backend.db import session_scope
from backend.db.models import CaseORM, UserORM

PNG = b"\x89PNG\r\n\x1a\n" + b"x" * 64


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(assembler.evidence_loader, "evidence_dir", tmp_path)  # không ghi vào data/
    with TestClient(app) as c:
        with session_scope() as s:
            if not s.query(UserORM).filter_by(user_ref="DEMO_D001").first():
                s.add(UserORM(user_ref="DEMO_D001", role="DRIVER", display_name="d", password_hash=hash_password(str(time.time()))))
            case = s.query(CaseORM).filter_by(case_id="DEMO_C002").first()
            if case and case.status == "REVIEW_COMPLETED":
                pytest.skip("DEMO_C002 đã hoàn thành")
        c.cookies.set(settings.session_cookie_name, make_session_token("DEMO_D001"))
        yield c


def _up(c, data=PNG, mime="image/png", case="DEMO_C002"):
    return c.post(f"/api/cases/{case}/evidence", files={"file": ("a.png", data, mime)})


def test_same_file_twice_returns_same_evidence(client, tmp_path):
    first, second = _up(client), _up(client)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["evidence_id"] == second.json()["evidence_id"]
    assert len((tmp_path / "manifest.jsonl").read_text().splitlines()) == 1


def test_delete_uploaded_evidence_drops_manifest_and_file(client, tmp_path):
    ev = _up(client, data=PNG + b"sai-anh").json()
    assert client.delete(f"/api/cases/DEMO_C002/evidence/{ev['evidence_id']}").status_code == 200
    assert ev["evidence_id"] not in (tmp_path / "manifest.jsonl").read_text()
    assert not (tmp_path / ev["storage_ref"]).exists()
    assert client.delete(f"/api/cases/DEMO_C002/evidence/{ev['evidence_id']}").status_code == 404


def test_content_must_match_declared_type(client):
    assert _up(client, data=b"not a png at all").status_code == 415


def test_finished_case_rejects_upload_and_appeal(client):
    assert _up(client, case="DEMO_C001").status_code == 409
    r = client.post("/api/cases/DEMO_C001/appeal", json={"explanation": "giải trình đủ dài rồi", "evidence_ids": []})
    assert r.status_code == 409
