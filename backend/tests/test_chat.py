import unittest

from fastapi.testclient import TestClient

from app.main import app


class ChatEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_reports_agent_summary(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertIn("agent_mode", data)
        self.assertIn("llm_provider", data)
        self.assertIn("active_agent", data)

    def test_chat_accepts_message_and_thread_id(self):
        response = self.client.post(
            "/chat",
            json={"message": "Hello backend", "thread_id": "thread-1"},
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["thread_id"], "thread-1")
        self.assertEqual(data["role"], "assistant")
        self.assertIn("Hello backend", data["message"])
        self.assertIn("agent", data["message"])

    def test_chat_keeps_memory_by_thread_id(self):
        self.client.post(
            "/chat",
            json={"message": "第一轮消息", "thread_id": "memory-thread"},
        )
        response = self.client.post(
            "/chat",
            json={"message": "第二轮消息", "thread_id": "memory-thread"},
        )

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("第二轮消息", data["message"])
        self.assertIn("2 轮用户消息", data["message"])

    def test_chat_rejects_empty_message(self):
        response = self.client.post(
            "/chat",
            json={"message": "   ", "thread_id": "thread-1"},
        )

        self.assertEqual(response.status_code, 422)

    def test_chat_sessions_list_includes_saved_conversation(self):
        thread_id = "sidebar-thread"

        self.client.post(
            "/chat",
            json={"message": "侧边栏测试消息", "thread_id": thread_id},
        )
        response = self.client.get("/chat/sessions")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("conversations", data)
        self.assertTrue(
            any(conversation["id"] == thread_id for conversation in data["conversations"])
        )

    def test_chat_session_detail_returns_saved_messages(self):
        thread_id = "restore-thread"

        self.client.post(
            "/chat",
            json={"message": "恢复测试消息", "thread_id": thread_id},
        )
        response = self.client.get(f"/chat/sessions/{thread_id}")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["thread_id"], thread_id)
        self.assertTrue(any(message["role"] == "user" for message in data["messages"]))
        self.assertTrue(
            any("恢复测试消息" in message["content"] for message in data["messages"])
        )

    def test_chat_stream_returns_sse_chunks_and_done_marker(self):
        with self.client.stream(
            "POST",
            "/chat/stream",
            json={"message": "Hello stream", "thread_id": "stream-thread"},
        ) as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn("text/event-stream", response.headers["content-type"])
            lines = [line for line in response.iter_lines() if line]

        self.assertTrue(lines)
        self.assertTrue(any('"object":"chat.completion.chunk"' in line for line in lines))
        self.assertTrue(any("[DONE]" in line for line in lines))

    def test_chat_stream_keeps_memory_by_thread_id(self):
        with self.client.stream(
            "POST",
            "/chat/stream",
            json={"message": "第一轮流式消息", "thread_id": "stream-memory-thread"},
        ) as first_response:
            self.assertEqual(first_response.status_code, 200)
            list(first_response.iter_lines())

        with self.client.stream(
            "POST",
            "/chat/stream",
            json={"message": "第二轮流式消息", "thread_id": "stream-memory-thread"},
        ) as second_response:
            self.assertEqual(second_response.status_code, 200)
            payload_lines = [line for line in second_response.iter_lines() if line]

        combined_payload = "\n".join(payload_lines)
        self.assertIn("第二轮流式消息", combined_payload)
        self.assertIn("2 轮用户消息", combined_payload)

    def test_chat_stream_persists_session_transcript(self):
        thread_id = "stream-session-thread"

        with self.client.stream(
            "POST",
            "/chat/stream",
            json={"message": "流式落库测试", "thread_id": thread_id},
        ) as response:
            self.assertEqual(response.status_code, 200)
            list(response.iter_lines())

        session_response = self.client.get(f"/chat/sessions/{thread_id}")
        self.assertEqual(session_response.status_code, 200)
        data = session_response.json()
        self.assertTrue(
            any("流式落库测试" in message["content"] for message in data["messages"])
        )


if __name__ == "__main__":
    unittest.main()
