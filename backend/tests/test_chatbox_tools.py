import os
import sys
import types
import unittest
from unittest.mock import patch

from app.chatbox.tools import build_chatbox_tools


class ChatboxToolsTest(unittest.TestCase):
    def test_skips_web_search_without_tavily_key(self):
        """未配置 Tavily key 时，不应该注册联网搜索工具。

        使用场景：本地学习和 CI 测试通常不会配置真实搜索 key。
        实现效果：确认后端仍然只返回基础工具，避免因为缺少外部服务配置导致启动失败。
        """

        with patch.dict(os.environ, {}, clear=True):
            tools = build_chatbox_tools()

        tool_names = {tool.name for tool in tools}
        self.assertIn("lookup_chatbox_capability", tool_names)
        self.assertNotIn("web_search", tool_names)

    def test_registers_web_search_when_tavily_key_exists(self):
        """配置 Tavily key 后，应该把 web_search 追加到工具列表。

        使用场景：开发者在 backend/.env 中填写 TAVILY_API_KEY 后启动后端。
        实现效果：用假的 langchain_tavily 模块验证注册逻辑，不触发真实网络请求。
        """

        class FakeTavilySearch:
            def __init__(self, **kwargs):
                self.name = kwargs["name"]
                self.description = kwargs["description"]
                self.max_results = kwargs["max_results"]
                self.topic = kwargs["topic"]

        fake_module = types.SimpleNamespace(TavilySearch=FakeTavilySearch)

        with patch.dict(
            os.environ,
            {"TAVILY_API_KEY": " tavily-key "},
            clear=True,
        ):
            with patch.dict(sys.modules, {"langchain_tavily": fake_module}):
                tools = build_chatbox_tools()
                self.assertEqual(os.environ["TAVILY_API_KEY"], "tavily-key")

        web_search = next(tool for tool in tools if tool.name == "web_search")
        self.assertEqual(web_search.max_results, 5)
        self.assertEqual(web_search.topic, "general")
        self.assertIn("实时信息", web_search.description)

    def test_web_search_flag_can_disable_tavily(self):
        """关闭 DEER_FLOW_ENABLE_WEB_SEARCH 后，即使有 key 也不注册搜索工具。

        使用场景：开发者想临时禁用联网能力，但又不想删除本地 API key 时调用。
        实现效果：确认显式关闭开关的优先级高于 TAVILY_API_KEY。
        """

        with patch.dict(
            os.environ,
            {
                "DEER_FLOW_ENABLE_WEB_SEARCH": "false",
                "TAVILY_API_KEY": "tavily-key",
            },
            clear=True,
        ):
            tools = build_chatbox_tools()

        tool_names = {tool.name for tool in tools}
        self.assertIn("lookup_chatbox_capability", tool_names)
        self.assertNotIn("web_search", tool_names)


if __name__ == "__main__":
    unittest.main()
