"""chatbox agent 的统一协议层。

这个文件定义了工厂层眼里的“一个 agent 至少要会什么”。
它不是具体实现，而是一份最小接口约定。
"""

from collections.abc import AsyncIterator
from typing import Protocol

from ..models import AgentReply, AgentStreamEvent


class ChatAgent(Protocol):
    """所有 chat agent 都需要遵守的最小接口。

    使用场景：工厂层需要以统一方式持有 Local、LangGraph 和 DeepAgents 三种实现时使用。
    实现效果：上层只依赖统一协议，而不需要知道具体 agent 的内部执行细节。
    """

    def invoke(self, message: str, thread_id: str) -> AgentReply:
        """根据用户消息和 `thread_id` 返回最终助手回复。

        使用场景：`POST /chat` 这种同步接口需要一次性拿到最终结果时调用。
        实现效果：返回完整的 `AgentReply`，适合同步 HTTP 请求直接序列化响应。
        """

        # Protocol 只定义“必须长成什么样”，不提供真实实现。
        # 具体逻辑要由 LocalChatAgent、LangGraphChatAgent 和 DeepAgentsChatAgent 各自完成。
        ...

    def stream_invoke(
        self,
        message: str,
        thread_id: str,
    ) -> AsyncIterator[AgentStreamEvent]:
        """根据用户消息和 `thread_id` 返回增量事件流。

        使用场景：`POST /chat/stream` 这种流式接口需要逐步把回复推给前端时调用。
        实现效果：返回一段 `AgentStreamEvent` 异步序列，事件顺序至少满足：
        `start -> delta... -> done`，失败时返回 `error`。

        它和 `invoke(...)` 的区别：
        - `invoke(...)`：关心最终结果，适合同步接口。
        - `stream_invoke(...)`：关心过程中的增量事件，适合 SSE 或 WebSocket 这类流式接口。
        """

        # 这里同样只是协议声明，不是具体实现。
        # 真正的流式逻辑分别在 Local / LangGraph / DeepAgents 三个实现类里。
        ...
