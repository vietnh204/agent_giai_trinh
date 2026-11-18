"""RAG theo phiên bản: lọc as_of, version mới nhất, ghim version, bỏ DRAFT/SUPERSEDED."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest

from backend.loaders.policy_loader import PolicyLoader, select_versions
from schemas.chatbot import CitationRef


def _row(version, status="APPROVED", start="2026-01-01T00:00:00+00:00", end=None, clause="R1"):
    return {"policy_id": "P1", "version": version, "status": status, "tenant_id": "T", "market": "VN",
            "use_case_codes": ["UC"], "effective_from": start, "effective_to": end, "clause_id": clause,
            "text": f"điều khoản {version}", "source_ref": f"policy:P1:{version}:{clause}"}


@pytest.fixture()
def loader(tmp_path):
    (tmp_path / "policies").mkdir()
    rows = [
        _row("1.0", end="2026-06-01T00:00:00+00:00"),
        _row("2.0", start="2026-06-01T00:00:00+00:00"),
        _row("2.0", start="2026-06-01T00:00:00+00:00", clause="R2"),
        _row("3.0", status="DRAFT", start="2026-06-01T00:00:00+00:00"),
        _row("1.5", status="SUPERSEDED", start="2026-01-01T00:00:00+00:00"),
    ]
    (tmp_path / "policies" / "metadata.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return PolicyLoader(data_dir=tmp_path)


CASE = {"tenant_id": "T", "market": "VN", "use_case_code": "UC", "occurred_at": "2026-03-01T00:00:00+00:00"}


def _versions(loader, **kw):
    return sorted({p["version"] for p in loader.load_applicable(CASE, **kw)})


def test_default_uses_occurred_at_and_skips_non_approved(loader):
    assert _versions(loader) == ["1.0"]


def test_as_of_boundary_effective_to_is_exclusive(loader):
    before = datetime(2026, 5, 31, 23, 59, 59, tzinfo=timezone.utc)
    at = datetime(2026, 6, 1, tzinfo=timezone.utc)
    assert _versions(loader, as_of=before) == ["1.0"]
    got = loader.load_applicable(CASE, as_of=at)
    assert {p["version"] for p in got} == {"2.0"} and len(got) == 2  # cả hai điều khoản của v2.0


def test_pinned_version(loader):
    assert _versions(loader, policy_version="2.0", as_of=datetime(2026, 7, 1, tzinfo=timezone.utc)) == ["2.0"]
    assert _versions(loader, policy_version="9.9") == []


def test_overlapping_versions_pick_latest():
    rows = [_row("1.0"), _row("2.0"), _row("10.0")]
    assert [r["version"] for r in select_versions(rows, lambda r: r)] == ["10.0"]  # so sánh số, không so chuỗi


def test_citation_carries_version():
    c = CitationRef(policy_id="P1", clause_id="R1", text="x", source_ref="policy:P1:2.0:R1", version="2.0",
                    effective_from="2026-06-01T00:00:00+00:00")
    assert c.model_dump()["version"] == "2.0" and c.effective_to is None
