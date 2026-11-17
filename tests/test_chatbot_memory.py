"""Comprehensive unit tests for Driver Chatbot Session Memory and Context-Aware Query Rewriting."""
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from backend.config import Settings
from backend.db import init_db, session_scope, ChatRepository, ChatSessionORM, ChatMessageORM
from backend.chatbot_rag.decomposer import QueryDecomposer
from backend.chatbot_rag.generator import ChatbotGenerator
from backend.chatbot_rag.pipeline import ChatbotRAGPipeline
from schemas.chatbot import ChatMessage, ChatbotQueryRequest, MessageRole
from fastapi.testclient import TestClient


class TestChatbotMemory(unittest.IsolatedAsyncioTestCase):
    """Test suite for Chatbot Memory, Session Persistence & Query Rewriting."""

    def setUp(self) -> None:
        init_db()
        self.settings = Settings(
            nvidia_api_key="",
            deepseek_api_key="",
            enable_nim_embeddings=False,
            chatbot_reranker_threshold=0.35,
            chatbot_max_history_turns=4,
        )
        self.chat_repo = ChatRepository()
        self.test_session_id = "test_sess_memory_001"

    def tearDown(self) -> None:
        self.chat_repo.delete_session(self.test_session_id)

    # ── 1. Database & Repository CRUD ──────────────────────────────────────────

    def test_chat_repository_session_lifecycle(self) -> None:
        """Test creating, reading, listing and deleting persistent chat sessions."""
        sess = self.chat_repo.get_or_create_session(
            session_id=self.test_session_id,
            driver_ref="DRV_TEST_99",
            case_id="DEMO_C001",
        )
        self.assertEqual(sess.session_id, self.test_session_id)
        self.assertEqual(sess.driver_ref, "DRV_TEST_99")

        # Add User message
        m1 = self.chat_repo.add_message(
            session_id=self.test_session_id,
            role="user",
            content="Xe tôi bị hỏng trên đường thì nộp giấy tờ gì?",
        )
        self.assertEqual(m1.role, "user")

        # Add Assistant message with citations
        m2 = self.chat_repo.add_message(
            session_id=self.test_session_id,
            role="assistant",
            content="Bạn cần nộp biên lai sửa xe và liên hệ điều phối.",
            citations=[{"clause_id": "BREAKDOWN_01", "policy_id": "DEMO_POLICY_11"}],
        )
        self.assertEqual(m2.role, "assistant")

        # Fetch messages
        messages = self.chat_repo.get_session_messages(self.test_session_id)
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["content"], "Xe tôi bị hỏng trên đường thì nộp giấy tờ gì?")
        self.assertEqual(messages[1]["citations"][0]["clause_id"], "BREAKDOWN_01")

        # List sessions by driver
        driver_sessions = self.chat_repo.list_driver_sessions("DRV_TEST_99")
        self.assertTrue(any(s["session_id"] == self.test_session_id for s in driver_sessions))

    # ── 2. Context-Aware Query Rewriting & Decomposition with History ─────────

    async def test_decomposer_rewrites_follow_up_with_history(self) -> None:
        """Test that follow-up questions without explicit subject are enriched using history."""
        decomposer = QueryDecomposer(settings=self.settings)

        history = [
            ChatMessage(role=MessageRole.USER, content="Xe tôi bị hỏng chết máy trên đường thì cần giấy tờ gì?"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Theo BREAKDOWN_01, bạn cần hóa đơn cứu hộ và báo điều phối."),
        ]

        # Follow-up single question missing subject: "Vậy nộp ở đâu?"
        follow_up_single = "Vậy nộp ở đâu và thời hạn là bao lâu?"
        sub_queries = await decomposer.decompose(follow_up_single, history=history)

        self.assertTrue(len(sub_queries) >= 1)
        # Should contextualize with breakdown topic
        combined_text = " ".join(sub_queries).lower()
        self.assertTrue(
            "hỏng" in combined_text or "xe" in combined_text or "đường" in combined_text,
            f"Expected topic enrichment in sub_queries, got: {sub_queries}",
        )

    async def test_decomposer_preserves_independent_query_despite_history(self) -> None:
        """Test that an independent question with clear subject is NOT falsely rewritten."""
        decomposer = QueryDecomposer(settings=self.settings)

        history = [
            ChatMessage(role=MessageRole.USER, content="Xe tôi bị hỏng chết máy trên đường thì cần giấy tờ gì?"),
            ChatMessage(role=MessageRole.ASSISTANT, content="Theo BREAKDOWN_01, bạn cần hóa đơn cứu hộ."),
        ]

        # Independent question on a different topic
        independent_q = "Quy định về việc mua nhiên liệu và đổ xăng dầu như thế nào?"
        sub_queries = await decomposer.decompose(independent_q, history=history)

        self.assertEqual(len(sub_queries), 1)
        self.assertIn("nhiên liệu", sub_queries[0].lower())

    # ── 3. Pipeline Session Memory Persistence ────────────────────────────────

    async def test_pipeline_persists_and_restores_session_history(self) -> None:
        """Test that sending queries with session_id automatically persists and restores history."""
        pipeline = ChatbotRAGPipeline(settings=self.settings, chat_repo=self.chat_repo)

        # Turn 1: Ask about trip flag reason
        req1 = ChatbotQueryRequest(
            message="Tại sao chuyến đi của tôi bị cảnh báo cờ vi phạm lộ trình?",
            session_id=self.test_session_id,
            driver_ref="DRV_TEST_99",
            tenant_id="DEMO_TENANT",
            market="VN",
            use_case_code="DEMO_TRIP_ROUTE_REVIEW",
        )
        resp1 = await pipeline.answer_query(req1)
        self.assertEqual(resp1.session_id, self.test_session_id)
        self.assertTrue(len(resp1.answer) > 0)

        # Verify DB has 2 messages (user + assistant)
        db_msgs = self.chat_repo.get_session_messages(self.test_session_id)
        self.assertEqual(len(db_msgs), 2)
        self.assertEqual(db_msgs[0]["role"], "user")
        self.assertEqual(db_msgs[1]["role"], "assistant")

        # Turn 2: Follow-up question with EMPTY history in request (must auto-load from session DB)
        req2 = ChatbotQueryRequest(
            message="Vậy thời hạn gửi giải trình là mấy ngày?",
            session_id=self.test_session_id,
            driver_ref="DRV_TEST_99",
            history=[],  # Client does not pass history; server must load from session DB
            tenant_id="DEMO_TENANT",
            market="VN",
            use_case_code="DEMO_TRIP_ROUTE_REVIEW",
        )
        resp2 = await pipeline.answer_query(req2)
        self.assertEqual(resp2.session_id, self.test_session_id)
        self.assertTrue(len(resp2.answer) > 0)

        # DB now must have 4 messages
        db_msgs_after = self.chat_repo.get_session_messages(self.test_session_id)
        self.assertEqual(len(db_msgs_after), 4)

    # ── 4. Generator History Window & Conversation Summary ─────────────────────

    def test_generator_summarizes_older_turns_when_exceeding_max_turns(self) -> None:
        """Test that generator creates a summary system message when history exceeds max turns."""
        self.settings.chatbot_max_history_turns = 2
        generator = ChatbotGenerator(settings=self.settings)

        long_history = [
            ChatMessage(role=MessageRole.USER, content="Tôi bị gắn cờ vi phạm chuyến xe."),
            ChatMessage(role=MessageRole.ASSISTANT, content="Chuyến đi của bạn bị gắn cờ rà soát."),
            ChatMessage(role=MessageRole.USER, content="Lý do là vì xe tôi bị chết máy."),
            ChatMessage(role=MessageRole.ASSISTANT, content="Nếu xe hỏng, bạn cần nộp biên lai sửa chữa."),
            ChatMessage(role=MessageRole.USER, content="Tôi đã có hóa đơn gara rồi."),
            ChatMessage(role=MessageRole.ASSISTANT, content="Tốt, hãy gửi ảnh hóa đơn qua ứng dụng."),
        ]

        messages = generator._build_messages(
            query="Vậy hạn chót nộp là bao lâu?",
            context="Quy định GUIDE_01: thời hạn giải trình là 48 giờ.",
            history=long_history,
        )

        roles = [m["role"] for m in messages]
        self.assertIn("system", roles)
        system_contents = [m["content"] for m in messages if m["role"] == "system"]
        has_summary = any("Tóm tắt ngữ cảnh" in c for c in system_contents)
        self.assertTrue(has_summary, f"Expected summary in system messages, got: {system_contents}")

    # ── 5. FastAPI Endpoints for Session History ──────────────────────────────

    def test_api_session_endpoints(self) -> None:
        """Test GET /api/chat/sessions/{id}/history and DELETE /api/chat/sessions/{id}."""
        from backend.api import app, settings
        from backend.auth import hash_password, make_session_token
        from backend.db import session_scope
        from backend.db.models import UserORM

        client = TestClient(app)
        # History is private to the driver who owns the session, so log in as that driver.
        with session_scope() as s:
            if not s.query(UserORM).filter_by(user_ref="DRV_TEST_99").first():
                s.add(UserORM(user_ref="DRV_TEST_99", role="DRIVER", display_name="DRV_TEST_99", password_hash=hash_password("x")))

        def _drop_user() -> None:
            with session_scope() as s:
                s.query(UserORM).filter_by(user_ref="DRV_TEST_99").delete()

        self.addCleanup(_drop_user)
        client.cookies.set(settings.session_cookie_name, make_session_token("DRV_TEST_99"))

        # 1. Create a session with 2 messages in repo
        self.chat_repo.get_or_create_session(self.test_session_id, driver_ref="DRV_TEST_99")
        self.chat_repo.add_message(self.test_session_id, role="user", content="Xin chào")
        self.chat_repo.add_message(self.test_session_id, role="assistant", content="Chào bạn, tôi là Manucian AI.")

        # 2. GET session history
        resp = client.get(f"/api/chat/sessions/{self.test_session_id}/history")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["session_id"], self.test_session_id)
        self.assertEqual(data["total_messages"], 2)
        self.assertEqual(data["messages"][0]["content"], "Xin chào")

        # 3. DELETE session
        del_resp = client.delete(f"/api/chat/sessions/{self.test_session_id}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(del_resp.json()["status"], "deleted")

        # 4. GET deleted session should return 404
        get_after = client.get(f"/api/chat/sessions/{self.test_session_id}/history")
        self.assertEqual(get_after.status_code, 404)


if __name__ == "__main__":
    unittest.main()
