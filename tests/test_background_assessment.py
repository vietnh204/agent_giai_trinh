"""Thẩm định AI chạy nền: trả ngay RUNNING, cache kết quả, FAILED giữ nguyên tới khi retry, kết quả cũ bị bỏ."""
from __future__ import annotations

import threading
import time

import pytest

from backend import api


@pytest.fixture(autouse=True)
def _isolate(monkeypatch):
    api._assessments.clear()
    db: dict[str, dict] = {}  # thay bảng analysis_results bằng dict, không đụng DB thật
    monkeypatch.setattr(api, "_saved_assessment", lambda c: db.get(c))
    monkeypatch.setattr(api, "_store_assessment", lambda c, a: db.pop(c, None) if a is None else db.__setitem__(c, a))
    monkeypatch.setattr(api, "_save_analysis", lambda a: None)
    yield
    api._assessments.clear()


def _wait(case_id: str, status: str = "SUCCEEDED", timeout: float = 3.0) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        if api._assessments[case_id]["status"] == status:
            return api._assessments[case_id]
        time.sleep(0.01)
    raise AssertionError(f"{case_id} never reached {status}: {api._assessments[case_id]}")


def test_returns_running_immediately_then_caches(monkeypatch):
    gate = threading.Event()
    calls = []

    def slow(case_id):
        calls.append(case_id)
        gate.wait(2)
        return {"assessment": "SUPPORTED", "case_id": case_id}

    monkeypatch.setattr(api, "_run_ai_assessment", slow)
    assert api._ensure_assessment("C1")["status"] == "RUNNING"
    assert api._ensure_assessment("C1")["status"] == "RUNNING"  # không chạy trùng
    gate.set()
    assert _wait("C1")["assessment"]["assessment"] == "SUPPORTED"
    assert api._ensure_assessment("C1")["status"] == "SUCCEEDED"  # đọc cache, không chạy lại
    assert calls == ["C1"]


def test_failed_stays_until_retry(monkeypatch):
    monkeypatch.setattr(api, "_run_ai_assessment", lambda c: (_ for _ in ()).throw(RuntimeError("boom")))
    api._ensure_assessment("C2")
    _wait("C2", "FAILED")
    assert api._ensure_assessment("C2")["status"] == "FAILED"  # không tự chạy lại
    monkeypatch.setattr(api, "_run_ai_assessment", lambda c: {"assessment": "SUPPORTED"})
    assert api._ensure_assessment("C2", force=True)["status"] == "RUNNING"
    _wait("C2")


def test_newer_appeal_discards_stale_result(monkeypatch):
    gate = threading.Event()
    seen = []

    def run(case_id):
        n = len(seen)
        seen.append(n)
        if n == 0:
            gate.wait(2)  # lần chạy cũ bị giữ lại
        return {"assessment": f"RUN{n}"}

    monkeypatch.setattr(api, "_run_ai_assessment", run)
    api._ensure_assessment("C3", force=True)
    time.sleep(0.05)
    api._ensure_assessment("C3", force=True)  # tài xế gửi lại
    assert _wait("C3")["assessment"]["assessment"] == "RUN1"
    gate.set()
    time.sleep(0.2)
    assert api._assessments["C3"]["assessment"]["assessment"] == "RUN1"  # kết quả cũ không ghi đè


def test_result_is_persisted_and_survives_restart(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "_run_ai_assessment", lambda c: calls.append(c) or {"assessment": "SUPPORTED"})
    api._ensure_assessment("C4", force=True)
    _wait("C4")
    api._assessments.clear()  # giả lập restart backend: mất cache bộ nhớ, DB vẫn còn
    state = api._ensure_assessment("C4")
    assert state["status"] == "SUCCEEDED" and state["assessment"] == {"assessment": "SUPPORTED"}
    assert calls == ["C4"]  # không tính lại
