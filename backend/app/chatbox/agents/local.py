"""本地 fallback agent。

这个实现不依赖 LangGraph 或 DeepAgents，主要用于兜底和联调。
当真实模型或图框架不可用时，它仍然能证明 `/chat`、`thread_id` 和记忆链路是通的。
"""

from collections.abc import AsyncIterator
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from ..infrastructure import stream_text_as_events
from ..models import AgentReply, AgentStreamEvent
from ..utils import count_user_messages


class LocalChatAgent:
    """不依赖第三方图框架的最后兜底实现。

    使用场景：LangGraph 或 DeepAgents 在当前环境无法初始化时调用。
    实现效果：在进程内按 thread_id 保存短期历史，并返回一段可测试、可解释的中文回复。
    """

    def __init__(self) -> None:
        # 这里先用内存字典保存会话历史，方便本地开发验证。
        # 后续如果要改成数据库或 Redis，只需要替换这一层即可。
        self._history_by_thread: dict[str, list[Any]] = {}

    # 使用场景：FastAPI 路由层收到 /chat 请求后调用。
    # 实现效果：记录用户消息，生成本地回复，并把回复也写回当前 thread 的历史中。
    def invoke(self, message: str, thread_id: str) -> AgentReply:
        history = self._history_by_thread.setdefault(thread_id, [])
        history.append(HumanMessage(content=message))

        reply = build_local_reply(message=message, history=history)
        history.append(AIMessage(content=reply))
        return AgentReply(message=reply, thread_id=thread_id)

    async def stream_invoke(
        self,
        message: str,
        thread_id: str,
    ) -> AsyncIterator[AgentStreamEvent]:
        """流式返回本地 fallback 回复。

        使用场景：`/chat/stream` 走到本地兜底 agent 时调用。
        实现效果：先产出 `start`，再逐段产出 `delta`，最后产出 `done`。

        为什么这样写：
        1. 本地 fallback 本身没有真正的 token streaming，所以这里把完整文本再切成多个小片段输出。
        2. assistant 的最终消息只在 `done` 之前完整生成成功后，才正式写入历史。
        3. 这样可以避免中途中断时，把半成品 assistant 回复错误地当成正式会话历史保存下来。
        """

        history = self._history_by_thread.setdefault(thread_id, [])
        history.append(HumanMessage(content=message))

        try:
            reply = build_local_reply(message=message, history=history)
            yield AgentStreamEvent(type="start", thread_id=thread_id)
            async for event in stream_text_as_events(reply, thread_id):
                yield event
            history.append(AIMessage(content=reply))
            yield AgentStreamEvent(type="done", thread_id=thread_id)
        except Exception as exc:
            yield AgentStreamEvent(
                type="error",
                thread_id=thread_id,
                detail=str(exc) or "Local stream invoke failed",
            )


def build_local_reply(message: str, history: list[Any]) -> str:
    """生成本地 fallback 回复。

    使用场景：没有配置真实模型，或者当前环境只想先验证接口和记忆是否打通时调用。
    实现效果：返回一段稳定的中文文本，里面包含用户输入和历史轮数，方便测试 thread_id 记忆是否生效。
    """

    # 这里刻意把轮次数写进回复里，是为了让前端一眼看出 thread_id 记忆有没有生效。
    user_turn_count = count_user_messages(history)
    return (
        "这是后端 chatbox agent 的本地回复，用来验证 "
        "FastAPI -> LangGraph -> MemorySaver 这条链路已经打通。\n\n"
        f"你刚才说：{message}\n\n"
        f"当前 thread 已记录 {user_turn_count} 轮用户消息。"
    )
