"""chatbox 工具注册层。

这个文件只负责返回一组可注入到 LangGraph 或 DeepAgents 的工具。
后续要扩展网页搜索、RAG 或代码执行时，优先从这里继续加，不要把工具定义散落到 agent 文件里。
"""

import os

from langchain_core.tools import BaseTool, tool


WEB_SEARCH_ENABLED_ENV = "DEER_FLOW_ENABLE_WEB_SEARCH"
TAVILY_API_KEY_ENV = "TAVILY_API_KEY"
TAVILY_MAX_RESULTS = 5


def build_chatbox_tools() -> list[BaseTool]:
    """构建当前 chatbox 注册的工具列表。

    使用场景：LangGraph 的 tool_node 和 DeepAgents 初始化时调用。
    实现效果：把工具注册入口集中到一个文件；如果配置了 Tavily，就额外注册联网搜索工具。

    返回结果：
    - 一定会返回基础演示工具，保证本地 fallback 和普通聊天链路仍然能跑通。
    - 只有在 `DEER_FLOW_ENABLE_WEB_SEARCH` 没有关闭、且 `TAVILY_API_KEY` 非空时，才会追加 `web_search`。
    - 如果安装依赖缺失，会保留基础工具并打印提示，避免整个后端因为搜索工具不可用而启动失败。
    """

    @tool
    def lookup_chatbox_capability(question: str) -> str:
        """说明当前 chatbox 的能力边界和扩展方向。

        使用场景：模型判断用户是在问“你现在能做什么”“接下来能怎么扩展”时调用。
        实现效果：返回一段稳定的中文说明，帮助前端联调时验证工具调用链路已经打通。
        """

        return (
            "当前 chatbox 后端是一个 MVP：已经支持 FastAPI `/chat`、"
            "基于 thread_id 的内存会话、LangGraph 状态图，以及切换到 DeepAgents 的接口形状。"
            f"\n用户问题：{question}"
            "\n下一步最适合扩展的方向有三个："
            "1. 把当前内存记忆替换成数据库或 Redis；"
            "2. 接入检索、网页搜索或代码工具；"
            "3. 增加 `/chat/stream` SSE 流式输出。"
        )

    # 即使基础能力只有一个演示工具，也集中用列表维护。
    # 这样后续继续加工具时，LangGraph 和 DeepAgents 的接入点都不用改。
    tools: list[BaseTool] = [lookup_chatbox_capability]
    tavily_search_tool = build_tavily_search_tool()
    if tavily_search_tool is not None:
        tools.append(tavily_search_tool)

    return tools


def build_tavily_search_tool() -> BaseTool | None:
    """根据环境变量构建 Tavily 联网搜索工具。

    使用场景：`build_chatbox_tools()` 组装工具列表时调用。
    实现效果：当用户配置了 Tavily key 时，返回一个 LangChain 可识别的 `web_search` 工具；没配置时返回 None。

    传参方式：
    - 这个函数不接收参数，直接从环境变量读取配置。
    - `DEER_FLOW_ENABLE_WEB_SEARCH`：可选开关，默认开启；设置为 false/0/no/off 时关闭搜索。
    - `TAVILY_API_KEY`：Tavily 官方 API key；为空时不注册工具。

    返回结果：
    - 返回 `BaseTool`：上层会追加到 LangGraph / DeepAgents 工具列表里。
    - 返回 `None`：上层保持原工具列表，后端仍可正常启动。
    """

    if not is_web_search_enabled():
        return None

    tavily_api_key = os.getenv(TAVILY_API_KEY_ENV, "").strip()
    if not tavily_api_key:
        return None

    # Tavily 官方 LangChain 集成会读取 TAVILY_API_KEY。
    # 这里显式写回环境变量，是为了去掉首尾空格后再交给第三方工具读取。
    os.environ[TAVILY_API_KEY_ENV] = tavily_api_key

    try:
        from langchain_tavily import TavilySearch
    except ImportError:
        # 搜索能力是增强项，不应该因为依赖没安装就让整个聊天后端不可用。
        # 真正需要联网搜索时，按 requirements.txt 安装 langchain-tavily 即可。
        print("未安装 langchain-tavily，已跳过 Tavily 联网搜索工具。")
        return None

    return TavilySearch(
        name="web_search",
        description=(
            "联网搜索工具。适合查询实时信息、新闻、最新版本、价格、法规、"
            "近期事件和其他可能随时间变化的问题。输入应是清晰的自然语言搜索问题。"
            "返回结果通常包含 title、url 和 content 摘要；回答用户时必须引用来源链接。"
        ),
        max_results=TAVILY_MAX_RESULTS,
        topic="general",
    )


def is_web_search_enabled() -> bool:
    """判断是否允许注册联网搜索工具。

    使用场景：构建 Tavily 工具前调用。
    实现效果：读取 `DEER_FLOW_ENABLE_WEB_SEARCH`，把常见关闭写法统一识别为 False。

    返回结果：
    - 默认返回 True，因为只要没有 key，也不会真正注册搜索工具。
    - 当环境变量写成 false、0、no、off 时返回 False。
    """

    raw_value = os.getenv(WEB_SEARCH_ENABLED_ENV, "true").strip().lower()
    return raw_value not in {"false", "0", "no", "off"}
