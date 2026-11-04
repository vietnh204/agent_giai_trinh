"""Evidence loader — resolves evidence manifests and image/document files.

Evidence manifest fields: evidence_id, case_id, uploader_role, mime_type,
size_bytes, sha256, storage_ref, uploaded_at, claimed_captured_at, synthetic.
Files live in ``data/synthetic/evidence/`` and are addressed by ``storage_ref``.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.loaders.common import BaseLoader, read_jsonl, DATA_DIR


class EvidenceLoader(BaseLoader):
    """Load evidence metadata and resolve file paths."""

    def __init__(self, data_dir: Path | None = None) -> None:
        super().__init__(data_dir=data_dir)
        self.evidence_dir = self.data_dir / "evidence"

    def load_manifest(self, data_dir: Path | None = None) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        return read_jsonl(dd / "evidence" / "manifest.jsonl")

    def get_evidence(
        self, evidence_id: str, data_dir: Path | None = None
    ) -> dict[str, Any]:
        manifest = {x["evidence_id"]: x for x in self.load_manifest(data_dir)}
        if evidence_id not in manifest:
            raise ValueError(f"Unknown evidence: {evidence_id}")
        item = dict(manifest[evidence_id])
        item["file_path"] = (self.evidence_dir / item["storage_ref"]).resolve()
        item["exists"] = item["file_path"].is_file()
        return item

    def load(self, evidence_id: str, data_dir: Path | None = None) -> dict[str, Any]:
        """Load a single evidence item by ID (satisfies BaseLoader abstract method)."""
        return self.get_evidence(evidence_id, data_dir=data_dir)

    def get_evidence_for_case(
        self, case_id: str, data_dir: Path | None = None
    ) -> list[dict[str, Any]]:
        dd = data_dir or self.data_dir
        manifest = self.load_manifest(dd)
        result = []
        for item in manifest:
            if item["case_id"] == case_id:
                entry = dict(item)
                entry["file_path"] = (self.evidence_dir / entry["storage_ref"]).resolve()
                entry["exists"] = entry["file_path"].is_file()
                result.append(entry)
        return result

    def validate_case_ownership(
        self, evidence_id: str, case_id: str, data_dir: Path | None = None
    ) -> dict[str, Any]:
        """Reject cross-case evidence (theft / wrong-case linking)."""
        item = self.get_evidence(evidence_id, data_dir=data_dir)
        if item["case_id"] != case_id:
            raise ValueError(
                f"Cross-case evidence rejected: {evidence_id} belongs to "
                f"{item['case_id']}, not {case_id}"
            )
        return item


__all__ = ["EvidenceLoader"]
