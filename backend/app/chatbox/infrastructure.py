"""chatbox 基础设施层。

这里放的是“干脏活”的通用函数，比如创建模型、创建记忆存储、调用 runnable。
这些函数本身不决定业务流程，只是给 agent 层提供稳定的底层能力。
"""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

from langchain.chat_models import init_chat_model
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver

from .config import ChatboxConfig
from .models import AgentStreamEvent
from .utils import extract_last_assistant_message, stringify_message_content


FALLBACK_STREAM_CHUNK_DELAY_SECONDS = 0.01
_shared_memory_checkpointer: InMemorySaver | None = None


def build_chat_model(config: ChatboxConfig) -> BaseChatModel | None:
    """构建 LangChain 聊天模型对象。

    使用场景：LangGraph 或 DeepAgents 需要连接真实 LLM 时调用。
    实现效果：如果已经配置模型名，就返回一个可复用的 `BaseChatModel`；否则返回 `None`，让上层走本地兜底。

    传参方式：
    - `config` 需要传入一个 `ChatboxConfig` 实例，一般由 `load_chatbox_config()` 返回。

    参数包含的属性：
    - `config.agent_mode`：当前后端希望运行的 agent 模式，例如 `langgraph` 或 `deepagents`。
      这个函数本身不会直接用它创建模型，但上层工厂层通常会连同这个字段一起传下来。
    - `config.model`：模型名称，例如 `gpt-4.1-mini`。这是决定是否创建真实模型的关键字段。
    - `config.model_provider`：模型供应商名称，例如 `openai`。会直接传给 `init_chat_model(...)`。
    - `config.temperature`：采样温度，类型是 `float`。这里会放进 `model_kwargs`。
    - `config.api_key`：与平台无关的 API key。存在时会统一映射成 `api_key`。
    - `config.base_url`：与平台无关的 base URL。存在时会统一映射成 `base_url`。
    - `config.provider_options`：provider 专属的额外参数字典，会整体并入 `model_kwargs`。

    返回结果：
    - 返回 `BaseChatModel`：说明已经成功构建真实模型对象。
    - 返回 `None`：说明当前没有配置模型名，上层应继续走本地 fallback。
    """

    if not config.model:
        # 模型名为空时，不直接报错，而是返回 None。
        # 这样上层可以选择进入本地 fallback，而不是让整个服务不可用。
        return None

    model_kwargs: dict[str, Any] = {
        "temperature": config.temperature,
        **config.provider_options,
    }

    # 这里统一使用平台无关的 api_key/base_url。
    # 只要底层 provider 支持 LangChain 的通用入口，上层就不需要知道它到底是 OpenAI 还是 Anthropic。
    if config.api_key:
        model_kwargs["api_key"] = config.api_key
    if config.base_url:
        model_kwargs["base_url"] = config.base_url

    return init_chat_model(
        model=config.model,
        model_provider=config.model_provider,
        **model_kwargs,
    )


def create_memory_checkpointer() -> InMemorySaver:
    """创建 LangGraph 内存 checkpointer。

    使用场景：LangGraph 和 DeepAgents 都需要按 thread_id 保存短期会话历史时调用。
    实现效果：返回当前进程内共享的 `InMemorySaver`；服务重启后历史会丢失，但当前 MVP 足够验证记忆链路。

    传参方式：
    - 这个函数不需要任何参数，直接调用 `create_memory_checkpointer()` 即可。

    返回结果：
    - 返回 `InMemorySaver` 实例。
    - 这个实例会把会话历史保存在当前 Python 进程内存里，并按 `thread_id` 做区分。
    - 由于这里返回的是“同一份共享实例”，所以 agent 上下文记忆和前端可恢复聊天记录可以放进同一个内存仓库里。
    - 由于它不是数据库或 Redis，所以服务重启后历史不会保留。
    """

    # 这里用的是进程内共享内存存储。
    # 这样后端所有 agent、以及后续新增的“会话历史查询层”都能看到同一份数据。
    global _shared_memory_checkpointer
    if _shared_memory_checkpointer is None:
        _shared_memory_checkpointer = InMemorySaver()
    return _shared_memory_checkpointer


def build_runnable_input(message: str) -> dict[str, list[HumanMessage]]:
    """构建 runnable 的标准输入结构。

    使用场景：同步 `invoke(...)` 和异步 `astream_events(...)` 在把前端消息送进 LangGraph / DeepAgents 前都会调用。
    实现效果：统一把纯文本 `message` 包装成 `{"messages": [HumanMessage(...)]}` 的结构，避免不同调用路径自己拼装输入。

    参数如何传：
    - `message`：前端这一轮用户输入的纯文本字符串，例如 `"你好"`。

    返回值如何被上层使用：
    - 返回 `dict[str, list[HumanMessage]]`。
    - 上层会把它作为 runnable 的第一个位置参数传给 `.invoke(...)` 或 `.astream_events(...)`。
    """

    return {"messages": [HumanMessage(content=message)]}


def build_runnable_config(thread_id: str) -> dict[str, dict[str, str]]:
    """构建 runnable 的标准运行时配置。

    使用场景：同步和流式两条调用路径都需要把 `thread_id` 映射到 LangGraph / DeepAgents 认可的配置格式时调用。
    实现效果：统一产出 `{"configurable": {"thread_id": thread_id}}`，保证所有 agent 对会话记忆键的理解一致。

    参数如何传：
    - `thread_id`：前端生成并复用的会话 id，例如 `"thread-1710000000-abcd12"`。

    返回值如何被上层使用：
    - 返回配置字典。
    - 上层会把它作为 runnable 的第二个位置参数传给 `.invoke(...)` 或 `.astream_events(...)`。
    """

    return {"configurable": {"thread_id": thread_id}}


def invoke_runnable_app(app: Any, message: str, thread_id: str) -> dict[str, Any]:
    """调用 LangGraph 或 DeepAgents runnable。

    使用场景：不同 agent 都要把前端消息送进 runnable，并同步拿回最终执行结果时调用。
    实现效果：统一把前端 `thread_id` 映射到 `configurable.thread_id`，保持会话记忆键一致。

    参数如何传：
    - `app`：传入一个支持 `.invoke(input, config)` 的 runnable 对象。
      当前项目里通常是：
      - `builder.compile(...)` 返回的 LangGraph app；
      - `create_deep_agent(...)` 返回的 DeepAgents runnable。
    - `message`：前端本轮用户输入的纯文本字符串。
    - `thread_id`：前端生成并持续复用的会话 id。

    参数在内部会被整理成什么结构：
    - runnable 输入：`{"messages": [HumanMessage(content=message)]}`
    - runnable 配置：`{"configurable": {"thread_id": thread_id}}`

    返回结果：
    - 返回一个 `dict[str, Any]`。
    - 在当前项目里，上层通常会从返回结果里的 `messages` 字段中提取最后一条 assistant 消息。
    """

    return app.invoke(
        build_runnable_input(message),
        build_runnable_config(thread_id),
    )


async def stream_runnable_app_events(
    app: Any,
    message: str,
    thread_id: str,
) -> AsyncIterator[dict[str, Any]]:
    """流式读取 LangGraph 或 DeepAgents runnable 的底层事件。

    使用场景：agent 层希望尽量直接消费底层 runnable 的原生流事件，而不是先拿完整结果再切文本时调用。
    实现效果：统一封装 `.astream_events(...)` 的调用方式，并继续沿用同步路径里的 `messages + configurable.thread_id` 入参结构。

    参数如何传：
    - `app`：支持 `.astream_events(input, config, ...)` 的 runnable 对象。
    - `message`：前端本轮用户输入的纯文本。
    - `thread_id`：前端生成并复用的会话 id。

    参数在内部会被整理成什么结构：
    - 输入数据：`{"messages": [HumanMessage(content=message)]}`
    - 运行时配置：`{"configurable": {"thread_id": thread_id}}`

    返回值如何被上层使用：
    - 这是一个 `AsyncIterator[dict[str, Any]]`。
    - 上层 agent 会逐条消费这些原始事件，并从中提取 assistant 的文本增量或最终输出。

    失败约定：
    - 如果当前 runnable 根本不支持 `.astream_events(...)`，会抛出 `NotImplementedError`。
    - 这样上层 agent 可以显式退回到“同步 invoke -> agent 层切块”的 fallback 路径。
    """

    if not hasattr(app, "astream_events"):
        raise NotImplementedError("The runnable does not support astream_events().")

    astream_events = getattr(app, "astream_events")
    stream_input = build_runnable_input(message)
    stream_config = build_runnable_config(thread_id)

    try:
        async for event in astream_events(stream_input, stream_config, version="v2"):
            yield event
    except TypeError:
        # 不同版本的 LangChain / LangGraph 对 astream_events 的签名可能略有差异。
        # 这里先尝试带 version 的新接口，失败后再回退到更宽松的老签名。
        async for event in astream_events(stream_input, stream_config):
            yield event


def extract_stream_text_chunk(event: dict[str, Any]) -> str:
    """从 runnable 原始事件里提取 assistant 的文本增量。

    使用场景：LangGraph 或 DeepAgents 的 `stream_invoke(...)` 逐条消费底层事件，并判断某条事件是否带有 assistant 正文时调用。
    实现效果：遇到 `on_chat_model_stream` 一类事件时，提取其中新增的文本片段；其他事件则返回空字符串。

    参数如何传：
    - `event`：`stream_runnable_app_events(...)` 产出的一条原始事件字典。

    参数对象里包含什么关键字段：
    - `event["event"]`：事件名称，例如 `on_chat_model_stream`。
    - `event["data"]["chunk"]`：模型本次新增的消息块，通常带有 `content` 属性。

    返回值如何被上层使用：
    - 返回字符串。
    - 如果返回空字符串，上层表示“这条事件不是正文增量，可以忽略”。
    - 如果返回非空字符串，上层会把它包装成 `AgentStreamEvent(type="delta", ...)`。
    """

    event_name = str(event.get("event", ""))
    if event_name != "on_chat_model_stream":
        return ""

    data = event.get("data")
    if not isinstance(data, dict):
        return ""

    chunk = data.get("chunk")
    if chunk is None:
        return ""

    return stringify_message_content(getattr(chunk, "content", ""))


def extract_stream_output_text(event: dict[str, Any]) -> str:
    """从 runnable 原始事件里提取最终 assistant 输出文本。

    使用场景：底层 runnable 没有提供逐 token 文本流，但结束事件里可能已经包含最终输出时调用。
    实现效果：从 `event["data"]["output"]` 这类结束事件里尽量提取 assistant 最终文本，避免因为没有增量事件就不得不重新执行整条图。

    参数如何传：
    - `event`：`stream_runnable_app_events(...)` 产出的一条原始事件字典。

    参数对象里包含什么关键字段：
    - `event["event"]`：通常是某种 `*_end` 事件。
    - `event["data"]["output"]`：结束事件里附带的最终输出对象。
      在当前项目里，如果它是一个包含 `messages` 的字典，就可以复用既有提取逻辑拿到最后一条 assistant 文本。

    返回值如何被上层使用：
    - 返回最终 assistant 文本；如果这条事件不包含最终可展示输出，则返回空字符串。
    - 上层 agent 可以在“没有拿到增量 token”时，把这段完整文本再走一次本地切块 fallback，而不必重新调用模型。
    """

    data = event.get("data")
    if not isinstance(data, dict):
        return ""

    output = data.get("output")
    if not isinstance(output, dict):
        return ""

    messages = output.get("messages")
    if not isinstance(messages, list):
        return ""

    return extract_last_assistant_message(messages)


def split_text_for_streaming(text: str, max_chunk_length: int = 12) -> list[str]:
    """把完整文本切成多个较小的流式片段。

    使用场景：agent 暂时还拿不到真实 token 流，只能先拿到完整回复文本时调用。
    实现效果：优先按自然边界切分文本，边界不明显时按固定长度拆段，方便前端逐步渲染。

    参数如何传：
    - `text`：完整回复文本。
    - `max_chunk_length`：单段最大长度，默认 12 个字符。

    返回值如何被上层使用：
    - 返回 `list[str]`。
    - 上层通常会逐段把这些文本包装成 `AgentStreamEvent(type="delta", ...)`。
    """

    if not text:
        return []

    chunks: list[str] = []
    buffer = ""
    natural_boundaries = {"\n", "。", "！", "？", ".", "!", "?"}

    for char in text:
        buffer += char
        if char in natural_boundaries or len(buffer) >= max_chunk_length:
            chunks.append(buffer)
            buffer = ""

    if buffer:
        chunks.append(buffer)

    return [chunk for chunk in chunks if chunk]


async def stream_text_as_events(
    text: str,
    thread_id: str,
    chunk_delay_seconds: float = FALLBACK_STREAM_CHUNK_DELAY_SECONDS,
) -> AsyncIterator[AgentStreamEvent]:
    """把完整文本转换成一串 `delta` 流事件。

    使用场景：LocalChatAgent，或 LangGraph / DeepAgents 在拿不到原生流式能力时进行 agent 层 fallback 时调用。
    实现效果：把一段完整回复文本切成多个 `AgentStreamEvent(type="delta", ...)` 依次产出，并在片段之间保留一个很短的等待时间。

    参数如何传：
    - `text`：完整回复文本。
    - `thread_id`：当前会话 id，会写回每条 `delta` 事件。
    - `chunk_delay_seconds`：相邻文本片段之间的等待时间。

    返回值如何被上层使用：
    - 返回 `AsyncIterator[AgentStreamEvent]`。
    - 上层 agent 会在 `start` 和 `done` 之间消费这些 `delta` 事件。

    为什么这里保留一个极短延迟：
    - 纯文本切块如果完全无间隔，浏览器常常会把多段结果几乎同时显示出来。
    - 加一个很短的等待时间后，本地 fallback 也更接近真实流式体验。
    """

    for text_chunk in split_text_for_streaming(text):
        yield AgentStreamEvent(
            type="delta",
            thread_id=thread_id,
            text=text_chunk,
        )
        if chunk_delay_seconds > 0:
            await asyncio.sleep(chunk_delay_seconds)
