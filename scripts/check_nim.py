"""Kiểm tra kết nối NVIDIA NIM API và các model đã cấu hình.

Chạy:
    python scripts/check_nim.py

Yêu cầu: .env đã được tạo với NVIDIA_API_KEY hợp lệ.
"""
from __future__ import annotations

import sys
from pathlib import Path

from backend.config import get_settings
from backend.ocr import build_adapter
from backend.rag import EmbeddingAdapter, RerankAdapter
from backend.loaders import CaseAssembler


def check_settings() -> None:
    s = get_settings()
    print("=== Cấu hình NVIDIA NIM ===")
    print(f"  Base URL (chat):      {s.nvidia_base_url}")
    print(f"  Base URL (retrieval): {s.nim_retrieval_base_url}")
    print(f"  API Key:              {'đã cấu hình' if s.nvidia_api_key else 'CHƯA CẤU HÌNH'}")
    print(f"  Parse:                {s.nim_model_parse}")
    print(f"  Embed:                {s.nim_model_embed}")
    print(f"  Rerank:               {s.nim_model_rerank}")
    print(f"  VLM:                  {s.nim_model_vlm}")
    print(f"  Agent:                {s.nim_model_agent}")
    print()


def check_model_list() -> None:
    """Kiểm tra xem các model ID có trong danh sách model của NIM không."""
    import httpx

    s = get_settings()
    print("=== Kiểm tra model trên NIM API ===")
    try:
        resp = httpx.get(f"{s.nvidia_base_url}/v1/models", timeout=15)
        resp.raise_for_status()
        models = [m["id"] for m in resp.json().get("data", [])]
        nvidia_models = [m for m in models if m.startswith("nvidia/")]
        print(f"  Có {len(nvidia_models)} model NVIDIA trên endpoint.")
        for target in [
            s.nim_model_parse,
            s.nim_model_embed,
            s.nim_model_rerank,
            s.nim_model_vlm,
            s.nim_model_agent,
        ]:
            status = "✅ có sẵn" if target in models else "❌ KHÔNG TÌM THẤY"
            print(f"  {target}: {status}")
    except Exception as exc:  # noqa: BLE001
        print(f"  ❌ Không thể kết nối NIM API: {exc}")
    print()


def check_parse_adapter() -> None:
    """Kiểm tra adapter Parse NIM trên ảnh DEMO_E005.png."""
    from backend.loaders import CaseAssembler

    print("=== Kiểm tra OCR Parse Adapter ===")
    a = CaseAssembler()
    case = a.load_case("DEMO_C005")
    if not case["evidence"]:
        print("  ⚠️  Không có evidence trong DEMO_C005, bỏ qua.")
        print()
        return
    ev = case["evidence"][0]
    print(f"  Evidence: {ev['evidence_id']} ({ev['storage_ref']}), exists={ev['exists']}")
    try:
        adapter = build_adapter("parse")
        result = adapter.extract(ev["evidence_id"], ev["file_path"])
        print(f"  Status: {result.status}")
        if result.error_message:
            print(f"  Lỗi: {result.error_message}")
        if result.fields:
            for f in result.fields:
                print(f"  Field: {f.field} = {f.value!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"  ❌ Ngoại lệ: {exc}")
    print()


def check_embed_adapter() -> None:
    """Kiểm tra adapter Embed NIM."""
    print("=== Kiểm tra Embedding Adapter ===")
    try:
        adapter = EmbeddingAdapter()
        vecs = adapter.embed(["chào bạn", "đây là kiểm tra"])
        print(f"  Số vector: {len(vecs)}, chiều: {len(vecs[0]) if vecs else 0}")
        if vecs and all(v == 0.0 for v in vecs[0]):
            print("  ⚠️  Vector rỗng (API key chưa cấu hình hoặc lỗi gọi NIM)")
    except Exception as exc:  # noqa: BLE001
        print(f"  ❌ Ngoại lệ: {exc}")
    print()


def check_rerank_adapter() -> None:
    """Kiểm tra adapter Rerank NIM."""
    print("=== Kiểm tra Rerank Adapter ===")
    try:
        adapter = RerankAdapter()
        scored = adapter.rerank("điểm trả", ["điểm trả khác", "thời gian chuyến"], top_k=2)
        print(f"  Số kết quả: {len(scored)}")
        for idx, score in scored:
            print(f"  Chỉ số {idx}: điểm {score:.3f}")
        if all(s == 0.5 for _, s in scored):
            print("  ⚠️  Điểm mặc định (API key chưa cấu hình hoặc lỗi gọi NIM)")
    except Exception as exc:  # noqa: BLE001
        print(f"  ❌ Ngoại lệ: {exc}")
    print()


def main() -> None:
    check_settings()
    check_model_list()
    check_parse_adapter()
    check_embed_adapter()
    check_rerank_adapter()
    print("=== Hoàn tất kiểm tra ===")


if __name__ == "__main__":
    main()
