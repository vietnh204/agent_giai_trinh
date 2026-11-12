"""Unit tests for API rate limiting (15 requests per 1 minute)."""
from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.api import app, chat_rate_limiter
from schemas.chatbot import (
    ChatbotResponse,
    ChatbotStreamChunk,
    ChatbotStreamChunkType,
)


class TestRateLimiter(unittest.TestCase):
    """Test suite for Chat API rate limiting."""

    def setUp(self) -> None:
        chat_rate_limiter.reset()
        self.client = TestClient(app)

        # Mock mock_answer_query to avoid slow LLM/network calls
        self.mock_response = ChatbotResponse(
            answer="Xin chào, đây là câu trả lời thử nghiệm.",
            session_id="test_sess",
            citations=[],
            confidence_score=0.95,
        )

        async def mock_stream_gen(*args, **kwargs):
            yield ChatbotStreamChunk(
                type=ChatbotStreamChunkType.TOKEN,
                token="Xin chào",
            )
            yield ChatbotStreamChunk(
                type=ChatbotStreamChunkType.DONE,
                response=self.mock_response,
            )

        self.pipeline_patcher_query = patch(
            "backend.api.pipeline.answer_query",
            new=AsyncMock(return_value=self.mock_response),
        )
        self.pipeline_patcher_stream = patch(
            "backend.api.pipeline.answer_query_stream",
            side_effect=mock_stream_gen,
        )
        self.pipeline_patcher_query.start()
        self.pipeline_patcher_stream.start()

    def tearDown(self) -> None:
        self.pipeline_patcher_query.stop()
        self.pipeline_patcher_stream.stop()
        chat_rate_limiter.reset()

    def test_chat_endpoint_rate_limit(self) -> None:
        """Test POST /api/chat allows exactly 15 requests/min and blocks the 16th with 429."""
        payload = {"message": "Xin chào quy chế", "tenant_id": "DEMO_TENANT"}

        # First 15 requests must succeed
        for i in range(15):
            resp = self.client.post("/api/chat", json=payload)
            self.assertEqual(
                resp.status_code,
                200,
                f"Request #{i + 1} should have succeeded but got {resp.status_code}: {resp.text}",
            )

        # 16th request must be rejected with HTTP 429
        resp16 = self.client.post("/api/chat", json=payload)
        self.assertEqual(resp16.status_code, 429)
        self.assertIn("Retry-After", resp16.headers)
        data = resp16.json()
        self.assertEqual(
            data.get("detail"),
            "Đã vượt quá giới hạn 15 yêu cầu trong 1 phút. Vui lòng thử lại sau.",
        )

    def test_chat_stream_endpoint_rate_limit(self) -> None:
        """Test POST /api/chat/stream allows 15 requests and returns 429 on the 16th."""
        payload = {"message": "Hỏi về điểm trả khách", "tenant_id": "DEMO_TENANT"}

        # First 15 requests must succeed
        for i in range(15):
            resp = self.client.post("/api/chat/stream", json=payload)
            self.assertEqual(
                resp.status_code,
                200,
                f"Streaming request #{i + 1} should succeed, got {resp.status_code}",
            )

        # 16th request must be rejected with HTTP 429 before streaming begins
        resp16 = self.client.post("/api/chat/stream", json=payload)
        self.assertEqual(resp16.status_code, 429)
        data = resp16.json()
        self.assertEqual(
            data.get("detail"),
            "Đã vượt quá giới hạn 15 yêu cầu trong 1 phút. Vui lòng thử lại sau.",
        )

    def test_chatbot_query_legacy_endpoint_rate_limit(self) -> None:
        """Test legacy POST /chatbot/query allows 15 requests and returns 429 on the 16th."""
        payload = {"message": "Hỏi câu hỏi tương thích", "tenant_id": "DEMO_TENANT"}

        # First 15 requests must succeed
        for i in range(15):
            resp = self.client.post("/chatbot/query", json=payload)
            self.assertEqual(resp.status_code, 200)

        # 16th request must return HTTP 429
        resp16 = self.client.post("/chatbot/query", json=payload)
        self.assertEqual(resp16.status_code, 429)
        self.assertEqual(
            resp16.json().get("detail"),
            "Đã vượt quá giới hạn 15 yêu cầu trong 1 phút. Vui lòng thử lại sau.",
        )

    def test_rate_limit_per_client_ip(self) -> None:
        """Test rate limit is isolated between different client IP addresses."""
        ip1_headers = {"X-Forwarded-For": "192.168.1.101"}
        ip2_headers = {"X-Forwarded-For": "192.168.1.102"}
        payload = {"message": "IP isolation check"}

        # IP 1 uses up all 15 requests
        for _ in range(15):
            resp = self.client.post("/api/chat", json=payload, headers=ip1_headers)
            self.assertEqual(resp.status_code, 200)

        # IP 1 is blocked on request 16
        resp_ip1_blocked = self.client.post("/api/chat", json=payload, headers=ip1_headers)
        self.assertEqual(resp_ip1_blocked.status_code, 429)

        # IP 2 should still be allowed
        resp_ip2_allowed = self.client.post("/api/chat", json=payload, headers=ip2_headers)
        self.assertEqual(resp_ip2_allowed.status_code, 200)

    def test_rate_limit_per_session(self) -> None:
        """Test rate limit tracks individual sessions when session_id is provided."""
        payload_s1 = {"message": "Session 1 test", "session_id": "session_A"}
        payload_s2 = {"message": "Session 2 test", "session_id": "session_B"}

        # Session A sends 15 requests
        for _ in range(15):
            resp = self.client.post("/api/chat", json=payload_s1)
            self.assertEqual(resp.status_code, 200)

        # Session A is blocked on 16th
        resp_s1_blocked = self.client.post("/api/chat", json=payload_s1)
        self.assertEqual(resp_s1_blocked.status_code, 429)

        # Session B is still allowed
        resp_s2_allowed = self.client.post("/api/chat", json=payload_s2)
        self.assertEqual(resp_s2_allowed.status_code, 200)

    def test_sliding_window_eviction(self) -> None:
        """Test that timestamps outside the 60-second window are evicted."""
        key = "test_sliding_key"
        # Simulate 15 requests made 65 seconds ago
        old_time = 1000.0
        chat_rate_limiter._history[key] = [old_time] * 15

        # At time 1065.0 (> 60s later), check should allow new request
        with patch("time.time", return_value=1065.0):
            allowed, retry_after = chat_rate_limiter.is_allowed(key)
            self.assertTrue(allowed)
            self.assertEqual(retry_after, 0)
            # Active timestamps should now contain only the new request
            self.assertEqual(len(chat_rate_limiter._history[key]), 1)


if __name__ == "__main__":
    unittest.main()
