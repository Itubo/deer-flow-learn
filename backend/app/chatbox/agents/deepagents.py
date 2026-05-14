"""DeepAgents 版 chatbox agent。

这个实现的目标不是改掉前端接口，而是在不动 `/chat` 契约的前提下，把后端升级到更完整的 agent 体系。
因此它会尽量复用与 LangGraph 相同的 thread_id 和记忆语义。
"""

from collections.abc import AsyncIterator
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from ..config import ChatboxConfig, SYSTEM_PROMPT
from ..infrastructure import (
    build_chat_model,
    create_memory_checkpointer,
    extract_stream_output_text,
    extract_stream_text_chunk,
    invoke_runnable_app,
    stream_runnable_app_events,
    stream_text_as_events,
)
from ..models import AgentReply, AgentStreamEvent
from ..tools import build_chatbox_tools
from ..utils import extract_last_assistant_message


class DeepAgentsChatAgent:
    """基于 DeepAgents 的 chatbox agent 适配器。

    使用场景：设置 `DEER_FLOW_AGENT_MODE=deepagents`，并且已经配置真实模型时调用。
    实现效果：复用同一套 thread_id 和记忆策略，让后端从普通图升级到 deep agent 时不需要改前端接口。
    """

    def __init__(self, config: ChatboxConfig) -> None:
        self._config = config
        self._tools = build_chatbox_tools()
        self._chat_model = build_chat_model(config)
        if self._chat_model is None:
            # DeepAgents 当前不提供本地 fallback。
            # 如果连模型都没有，就明确抛错交给工厂层回退到其他实现。
            raise ValueError("DeepAgents 模式需要先配置真实 LLM 模型。")

        self._agent = build_deepagents_app(
            chat_model=self._chat_model,
            tools=self._tools,
        )

    # 使用场景：当项目切到 deepagents 模式后处理 /chat 请求时调用。
    # 实现效果：把请求交给 DeepAgents runnable，并从返回状态里抽出最终 assistant 文本。
    def invoke(self, message: str, thread_id: str) -> AgentReply:
        result = invoke_runnable_app(
            app=self._agent,
            message=message,
            thread_id=thread_id,
        )
        return AgentReply(
            message=extract_last_assistant_message(result["messages"]),
            thread_id=thread_id,
        )

    async def stream_invoke(
        self,
        message: str,
        thread_id: str,
    ) -> AsyncIterator[AgentStreamEvent]:
        """流式返回 DeepAgents 的 assistant 回复。

        使用场景：`/chat/stream` 需要逐步把 DeepAgents 的回复推给前端时调用。
        实现效果：优先尝试消费 DeepAgents runnable 的原生流式事件；如果当前依赖版本还拿不到稳定流式事件，再退回到“同步 invoke -> agent 层切块”的 fallback。

        为什么第一版允许 fallback：
        - 当前重点是先把 `stream_invoke(...)` 的统一接口和前后端协议跑通。
        - DeepAgents 的真流式能力可能受依赖版本影响。
        - 因此第一版允许它先复用同步回复，再在 agent 层切块，后续再逐步升级成原生 token 流。
        """

        try:
            async for event in stream_deepagents_reply(
                app=self._agent,
                message=message,
                thread_id=thread_id,
            ):
                yield event
            return
        except NotImplementedError:
            # 当前 runnable 没有原生流式能力时，再退回到同步 invoke。
            pass
        except Exception as exc:
            yield AgentStreamEvent(
                type="error",
                thread_id=thread_id,
                detail=str(exc) or "DeepAgents stream invoke failed",
            )
            return

        try:
            reply = self.invoke(message=message, thread_id=thread_id)
            yield AgentStreamEvent(type="start", thread_id=thread_id)
            async for event in stream_text_as_events(reply.message, thread_id):
                yield event
            yield AgentStreamEvent(type="done", thread_id=thread_id)
        except Exception as exc:
            yield AgentStreamEvent(
                type="error",
                thread_id=thread_id,
                detail=str(exc) or "DeepAgents fallback stream invoke failed",
            )


def build_deepagents_app(
    chat_model: BaseChatModel,
    tools: list[BaseTool],
) -> Any:
    """构建 DeepAgents runnable。

    使用场景：需要在不改前端 `/chat` 接口的前提下，把后端升级成更完整的 deep agent 时调用。
    实现效果：返回一个支持 `invoke` 的 runnable，并继续沿用 thread_id 对应的 `MemorySaver`。
    """

    # 放在函数内部导入，是为了让没有安装 deepagents 的环境也能正常导入整个项目。
    # 只有真的切到 deepagents 模式时，才需要这份依赖。
    from deepagents import create_deep_agent

    return create_deep_agent(
        model=chat_model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        checkpointer=create_memory_checkpointer(),
        name="deer-flow-chatbox",
    )


async def stream_deepagents_reply(
    app: Any,
    message: str,
    thread_id: str,
) -> AsyncIterator[AgentStreamEvent]:
    """把 DeepAgents 的底层流事件转换成统一的 `AgentStreamEvent`。

    使用场景：`DeepAgentsChatAgent.stream_invoke(...)` 希望优先使用原生流式能力时调用。
    实现效果：尽量从底层事件里提取 assistant 的文本增量；如果只有结束事件包含最终输出，也会在同一次执行里补做文本切块，而不是再次执行 agent。

    参数如何传：
    - `app`：`build_deepagents_app(...)` 构建出来的 runnable 对象。
    - `message`：当前这一轮用户输入的纯文本。
    - `thread_id`：前端生成并复用的会话 id。

    返回值如何被上层使用：
    - 返回 `AsyncIterator[AgentStreamEvent]`。
    - `DeepAgentsChatAgent.stream_invoke(...)` 会继续把这些事件向上 yield 给 SSE 适配层。
    """

    streamed_any_delta = False
    final_output_text = ""
    did_send_start = False

    async for raw_event in stream_runnable_app_events(
        app=app,
        message=message,
        thread_id=thread_id,
    ):
        text_chunk = extract_stream_text_chunk(raw_event)
        if text_chunk:
            if not did_send_start:
                did_send_start = True
                yield AgentStreamEvent(type="start", thread_id=thread_id)

            streamed_any_delta = True
            yield AgentStreamEvent(
                type="delta",
                thread_id=thread_id,
                text=text_chunk,
            )
            continue

        if not final_output_text:
            final_output_text = extract_stream_output_text(raw_event)

    if streamed_any_delta:
        yield AgentStreamEvent(type="done", thread_id=thread_id)
        return

    if final_output_text:
        yield AgentStreamEvent(type="start", thread_id=thread_id)
        async for event in stream_text_as_events(final_output_text, thread_id):
            yield event
        yield AgentStreamEvent(type="done", thread_id=thread_id)
        return

    raise RuntimeError("DeepAgents 执行完成，但没有产出可展示的 assistant 文本。")
