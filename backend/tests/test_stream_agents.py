import unittest

from app.chatbox.agents.local import LocalChatAgent


class LocalChatAgentStreamTest(unittest.IsolatedAsyncioTestCase):
    async def test_stream_invoke_emits_start_delta_done(self):
        agent = LocalChatAgent()

        events = [
            event
            async for event in agent.stream_invoke(
                message="你好，流式测试",
                thread_id="local-stream-thread",
            )
        ]

        self.assertTrue(events)
        self.assertEqual(events[0].type, "start")
        self.assertEqual(events[-1].type, "done")
        self.assertTrue(any(event.type == "delta" and event.text for event in events))

    async def test_stream_invoke_keeps_memory_by_thread_id(self):
        agent = LocalChatAgent()

        async for _ in agent.stream_invoke(
            message="第一次提问",
            thread_id="local-stream-memory-thread",
        ):
            pass

        second_events = [
            event
            async for event in agent.stream_invoke(
                message="第二次提问",
                thread_id="local-stream-memory-thread",
            )
        ]
        second_text = "".join(
            event.text or "" for event in second_events if event.type == "delta"
        )

        self.assertIn("第二次提问", second_text)
        self.assertIn("当前 thread 已记录 2 轮用户消息", second_text)


if __name__ == "__main__":
    unittest.main()
