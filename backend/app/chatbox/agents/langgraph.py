"""LangGraph 版 chatbox agent。

这是当前后端的默认实现。
它负责把“消息进入模型、是否继续调工具、工具执行后再回模型”这条流程组织成一个最小状态图。
"""

from collections.abc import AsyncIterator
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode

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
from ..models import AgentReply, AgentStreamEvent, ChatboxState
from ..tools import build_chatbox_tools
from ..utils import extract_last_assistant_message, extract_last_user_message
from .local import build_local_reply


class LangGraphChatAgent:
    """基于 LangGraph 的 chatbox agent。

    使用场景：默认模式下处理前端 chatbox 请求时调用。
    实现效果：按 thread_id 使用 MemorySaver 保存会话历史，并通过 call_model、should_continue、tool_node 组织对话流程。
    """

    def __init__(self, config: ChatboxConfig) -> None:
        self._config = config
        self._tools = build_chatbox_tools()
        self._chat_model = build_chat_model(config)
        # 图对象在初始化阶段只构建一次。
        # 后续每次请求只需要 invoke 或 stream_invoke，避免重复创建节点和 checkpointer。
        self._graph = build_langgraph_app(
            chat_model=self._chat_model,
            tools=self._tools,
        )

    # 使用场景：FastAPI 路由层需要同步拿到一个最终回复时调用。
    # 实现效果：把前端传来的 message 和 thread_id 送进 LangGraph，最后抽取最后一条 assistant 消息返回。
    def invoke(self, message: str, thread_id: str) -> AgentReply:
        result = invoke_runnable_app(
            app=self._graph,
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
        """流式返回 LangGraph 的 assistant 回复。

        使用场景：`/chat/stream` 需要逐步把 LangGraph 的回复推给前端时调用。
        实现效果：优先尝试消费 LangGraph / LangChain 的底层流式事件；如果当前环境拿不到原生流式能力，再退回到“同步 invoke -> agent 层切块”的 fallback。

        为什么第一版不暴露工具节点事件：
        - 当前目标是先把 assistant 文本稳定流出来。
        - 工具调用过程虽然仍会在图内部正常执行，但暂时不把 `tool_start / tool_end` 暴露给前端。
        - 这样前端协议可以先保持简单，只消费 `start / delta / done / error`。

        为什么 agent 层输出内部事件，而不是直接输出 SSE：
        - SSE 是路由层对外协议，未来可能继续复用到别的前端。
        - LangGraph agent 更适合只表达“开始了、追加了哪段文本、结束了、失败了”这些内部语义。
        """

        if self._chat_model is not None:
            try:
                async for event in stream_langgraph_reply(
                    app=self._graph,
                    message=message,
                    thread_id=thread_id,
                ):
                    yield event
                return
            except NotImplementedError:
                # 没有原生流式能力时，再显式回退到同步 invoke。
                pass
            except Exception as exc:
                yield AgentStreamEvent(
                    type="error",
                    thread_id=thread_id,
                    detail=str(exc) or "LangGraph stream invoke failed",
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
                detail=str(exc) or "LangGraph fallback stream invoke failed",
            )


def build_langgraph_app(
    chat_model: BaseChatModel | None,
    tools: list[BaseTool],
) -> Any:
    """构建 LangGraph 版 chatbox 状态图。

    使用场景：默认模式下处理聊天请求时调用。
    实现效果：把消息处理流程拆成 call_model、should_continue、tool_node 三个节点，结构上和后续正式 agent 保持一致。
    """

    # 如果模型和工具都存在，就先把工具绑定到模型。
    # 这样模型在返回 tool_calls 时，LangGraph 才知道下一步可以进入哪个工具节点。
    bound_model = chat_model.bind_tools(tools) if chat_model and tools else chat_model

    # 使用场景：图进入模型节点时调用。
    # 实现效果：有真实模型时调用 LangChain chat model；没有模型时返回一个本地 AIMessage，确保前后端链路仍能跑通。
    def call_model(state: ChatboxState) -> dict[str, list[BaseMessage]]:
        if bound_model is None:
            user_message = extract_last_user_message(state["messages"])
            reply = build_local_reply(message=user_message, history=state["messages"])
            return {"messages": [AIMessage(content=reply)]}

        # SYSTEM_PROMPT 放在最前面，保证每一轮模型调用都带上统一的后端角色设定。
        prompt_messages: list[BaseMessage] = [
            SystemMessage(content=SYSTEM_PROMPT),
            *state["messages"],
        ]
        assistant_message = bound_model.invoke(prompt_messages)
        return {"messages": [assistant_message]}

    # StateGraph 可以理解成“节点 + 边”的显式流程图。
    # 这里先把最基本的 call_model 节点接起来，再按是否有工具决定要不要补工具分支。
    builder = StateGraph(ChatboxState)
    builder.add_node("call_model", call_model)
    builder.add_edge(START, "call_model")

    if tools:
        # 这里即使现在只有一个演示工具，也先把 tool_node 结构放好。
        # 这样后续继续加工具时，只需要扩展工具列表，不需要重做图结构。
        builder.add_node("tool_node", ToolNode(tools))
        # `should_continue` 返回的是下一条边的名字。
        # 有 tool_calls 时转到 tool_node，没有就直接结束。
        builder.add_conditional_edges("call_model", should_continue)
        builder.add_edge("tool_node", "call_model")
    else:
        builder.add_edge("call_model", END)

    return builder.compile(checkpointer=create_memory_checkpointer())


async def stream_langgraph_reply(
    app: Any,
    message: str,
    thread_id: str,
) -> AsyncIterator[AgentStreamEvent]:
    """把 LangGraph 的底层流事件转换成统一的 `AgentStreamEvent`。

    使用场景：`LangGraphChatAgent.stream_invoke(...)` 希望优先使用原生流式能力时调用。
    实现效果：尽量从 LangGraph / LangChain 的底层事件中提取 assistant 文本增量；如果没有增量 token，但结束事件里带了最终输出，也会在同一次执行里补做文本切块，而不是重新执行整条图。

    参数如何传：
    - `app`：`build_langgraph_app(...)` 编译出的 runnable 图对象。
    - `message`：当前这一轮用户输入的纯文本。
    - `thread_id`：前端生成并复用的会话 id。

    返回值如何被上层使用：
    - 返回 `AsyncIterator[AgentStreamEvent]`。
    - `LangGraphChatAgent.stream_invoke(...)` 会直接把这些事件继续向上 yield 给 SSE 适配层。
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

    raise RuntimeError("LangGraph 执行完成，但没有产出可展示的 assistant 文本。")


def should_continue(state: ChatboxState) -> str:
    """判断 LangGraph 下一步是否进入工具节点。

    使用场景：call_model 节点返回 assistant 消息后，LangGraph 自动调用。
    实现效果：如果模型给出了 tool_calls，就进入 tool_node；否则直接结束本轮对话。
    """

    if not state["messages"]:
        return END

    last_message = state["messages"][-1]
    # LangChain / LangGraph 通常会把工具调用计划挂在 `tool_calls` 上。
    # 这里不需要关心工具具体是什么，只关心“有没有打算调工具”。
    tool_calls = getattr(last_message, "tool_calls", None)
    return "tool_node" if tool_calls else END
