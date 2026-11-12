"""Dynamic Question & Action Suggester derived from the 100 test cases dataset.

Analyzes the statistical distribution of flag reasons and explanations in cases.jsonl
to dynamically recommend the Top 5 most frequent questions and context-specific actions.
"""
from __future__ import annotations

import logging
from collections import Counter
from pathlib import Path
from typing import Any

from backend.config import Settings, get_settings
from backend.loaders.common import read_jsonl
from schemas.rag import ScoredChunk

logger = logging.getLogger(__name__)


# Knowledge mapping: Violation themes in the 100 cases mapped to driver questions & action guides
VIOLATION_THEMES = [
    {
        "id": "depot",
        "title": "Ghép kho / Xuất kho",
        "keywords": ["ghép kho", "xuất kho", "kho hàng", "kho", "depot"],
        "policy_codes": ["DEPOT"],
        "question": "Quy định ghép kho/xuất kho và thời gian lưu kho tối đa ra sao?",
        "action": "Đính kèm bản ghi hệ thống kho hoặc chữ ký xác nhận của thủ kho",
    },
    {
        "id": "breakdown",
        "title": "Hư hỏng xe / Cứu hộ",
        "keywords": ["hư hỏng", "hỏng xe", "cứu hộ", "sự cố xe", "chữa xe", "dầu máy", "breakdown"],
        "policy_codes": ["BREAKDOWN"],
        "question": "Quy trình báo hỏng xe và sửa chữa khẩn cấp cần giấy tờ gì?",
        "action": "Gửi ảnh chụp sự cố hỏng xe hoặc biên nhận từ xưởng sửa chữa/đội cứu hộ",
    },
    {
        "id": "maintenance",
        "title": "Lịch sử bảo trì xe",
        "keywords": ["bảo trì", "thay lốp", "xưởng", "nhà máy", "maint"],
        "policy_codes": ["MAINT"],
        "question": "Xe bảo trì ngoài lịch trình có bị coi là vi phạm không?",
        "action": "Đính kèm phiếu bảo trì có đóng dấu của xưởng hoặc xác nhận hệ thống",
    },
    {
        "id": "dispatch",
        "title": "Chỉ thị điều phối",
        "keywords": ["điều phối", "chỉ thị", "tổng đài", "lệnh", "dispatch"],
        "policy_codes": ["DISPATCH", "ROUTE"],
        "question": "Làm thế nào để chứng minh đi sai lộ trình do chỉ thị điều phối?",
        "action": "Đính kèm ảnh chụp màn hình tin nhắn hoặc lệnh điều phối từ tổng đài",
    },
    {
        "id": "gps_network",
        "title": "Thiết bị / GPS / Mất sóng",
        "keywords": ["gps", "mạng", "thiết bị", "mất sóng", "tín hiệu"],
        "policy_codes": ["GPS"],
        "question": "Mất tín hiệu GPS ngắn hạn hoặc mất sóng có bị kết luận vi phạm không?",
        "action": "Giải trình rõ thời gian, khu vực mất sóng và đính kèm nhật ký chuyến đi",
    },
    {
        "id": "route_change",
        "title": "Đổi điểm giao / Lệch tuyến",
        "keywords": ["điểm giao", "điểm trả", "đổi điểm", "lệch tuyến", "khách yêu cầu", "route"],
        "policy_codes": ["ROUTE"],
        "question": "Khách hàng yêu cầu đổi điểm trả thì tài xế cần làm gì để không bị cờ?",
        "action": "Chụp lại màn hình ứng dụng lúc khách đổi điểm hoặc tin nhắn yêu cầu của khách",
    },
    {
        "id": "rest_hours",
        "title": "Nghỉ ngơi tài xế",
        "keywords": ["nghỉ ngơi", "giờ lái", "nghỉ", "mệt mỏi", "rest"],
        "policy_codes": ["REST"],
        "question": "Quy định thời gian nghỉ ngơi tối thiểu sau 4 giờ lái liên tục là bao lâu?",
        "action": "Ghi rõ thời gian dừng nghỉ an toàn và kiểm tra nhật ký hành trình",
    },
    {
        "id": "traffic_incident",
        "title": "Sự cố giao thông / Đóng đường",
        "keywords": ["va chạm", "tai nạn", "đóng đường", "tắc đường", "cấm đường", "incident"],
        "policy_codes": ["INCIDENT", "GEOFENCE"],
        "question": "Đường bị cấm hoặc gặp sự cố va chạm giao thông giải trình ra sao?",
        "action": "Cung cấp hình ảnh hiện trường va chạm hoặc thông báo phân luồng giao thông",
    },
    {
        "id": "weather",
        "title": "Biến đổi thời tiết xấu",
        "keywords": ["thời tiết", "mưa", "bão", "ngập", "tầm nhìn", "weather"],
        "policy_codes": ["WEATHER"],
        "question": "Dừng xe do thời tiết xấu (mưa to, ngập nước) giải trình thế nào?",
        "action": "Cung cấp hình ảnh/video thời tiết thực tế tại thời điểm dừng đỗ an toàn",
    },
]


class CaseFAQEngine:
    """Computes dynamic suggestions and top questions based on actual cases.jsonl data."""

    def __init__(
        self,
        settings: Settings | None = None,
        data_dir: Path | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.data_dir = data_dir or self.settings.data_dir
        self._themes_ranked: list[dict[str, Any]] = []
        self._analyze_cases()

    def _analyze_cases(self) -> None:
        """Analyze 100 cases to dynamically calculate weights and rank top violation themes."""
        cases_file = Path(self.data_dir) / "cases.jsonl"
        reasons_counter = Counter()

        if cases_file.exists():
            try:
                cases = read_jsonl(cases_file)
                for c in cases:
                    reason = c.get("flag_reason", "").lower()
                    if reason:
                        reasons_counter[reason] += 1
            except Exception as exc:
                logger.warning("Could not read cases for FAQ analysis: %s", exc)

        ranked = []
        for theme in VIOLATION_THEMES:
            t = dict(theme)
            count = 0
            for reason, freq in reasons_counter.items():
                if any(kw in reason for kw in t["keywords"]):
                    count += freq
            t["frequency"] = count
            ranked.append(t)

        ranked.sort(key=lambda x: x["frequency"], reverse=True)
        self._themes_ranked = ranked

    def get_top_frequent_questions(self, top_k: int = 5) -> list[str]:
        """Return the Top K most frequent questions derived from the cases distribution."""
        if not self._themes_ranked:
            self._analyze_cases()

        return [t["question"] for t in self._themes_ranked[:top_k]]

    def get_recommended_actions(self, top_k: int = 5) -> list[dict[str, Any]]:
        """Return recommended actions and themes derived from the cases distribution."""
        if not self._themes_ranked:
            self._analyze_cases()

        return [
            {
                "id": t["id"],
                "title": t["title"],
                "action": t["action"],
                "question": t["question"],
                "frequency": t.get("frequency", 0),
            }
            for t in self._themes_ranked[:top_k]
        ]

    def get_contextual_suggestions(
        self,
        query: str,
        scored_chunks: list[ScoredChunk] | None = None,
        case_info: dict[str, Any] | None = None,
        top_k: int = 4,
    ) -> list[str]:
        """Dynamically build suggestions: combines matched action guides and related questions.
        
        Args:
            query: The user's query text.
            scored_chunks: Chunks retrieved by Two-Stage RAG.
            case_info: Case header metadata if bound to a specific case.
            top_k: Max suggestions to return.
        """
        suggestions: list[str] = []
        matched_themes: list[dict[str, Any]] = []

        query_lower = query.lower()
        flag_reason = (case_info.get("flag_reason", "") if case_info else "").lower()

        # 1. Match themes from retrieved policy clause IDs (e.g. DEPOT_01, MAINT_02, GPS_01)
        active_policy_prefixes = set()
        if scored_chunks:
            for sc in scored_chunks:
                cid = sc.chunk.metadata.get("clause_id", "").upper()
                for part in cid.split("_"):
                    active_policy_prefixes.add(part)

        # 2. Score themes by relevance to current query, policy prefixes, and case flag reason
        for theme in self._themes_ranked:
            relevance = 0
            # Policy match (highest signal)
            if any(code in active_policy_prefixes for code in theme["policy_codes"]):
                relevance += 10

            # Query keyword match
            if any(kw in query_lower for kw in theme["keywords"]):
                relevance += 5

            # Case flag reason match
            if flag_reason and any(kw in flag_reason for kw in theme["keywords"]):
                relevance += 8

            if relevance > 0:
                matched_themes.append((relevance, theme))

        matched_themes.sort(key=lambda x: x[0], reverse=True)

        # 3. Add action guidance from the top matched theme
        for _, theme in matched_themes[:2]:
            if theme["action"] not in suggestions:
                suggestions.append(theme["action"])

        # 4. Add relevant follow-up questions from top matched themes
        for _, theme in matched_themes:
            if len(suggestions) >= top_k:
                break
            q = f"Hỏi thêm: {theme['question']}"
            if q not in suggestions:
                suggestions.append(q)

        # 5. Fallback with top frequent questions from 100 cases if not enough
        if len(suggestions) < top_k:
            for theme in self._themes_ranked:
                if len(suggestions) >= top_k:
                    break
                q = f"Hỏi thêm: {theme['question']}"
                if q not in suggestions:
                    suggestions.append(q)

        return suggestions[:top_k]


__all__ = ["CaseFAQEngine", "VIOLATION_THEMES"]
