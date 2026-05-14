"""chatbox 流式输出适配层。

这个文件只负责把 agent 层内部事件编码成前端可消费的 SSE 文本帧。
它不再决定“回复文本从哪里来”或“怎么切块”；
这些职责已经下沉到各个 agent 的 `stream_invoke(...)` 和基础设施 helper 里。
"""

import time
import uuid
from collections.abc import AsyncIterator
import logging

from .agents.protocol import ChatAgent
from .history_store import ChatHistoryStore
from ..schemas import (
    ChatCompletionChunk,
    ChatCompletionChunkChoice,
    ChatCompletionDelta,
    ChatStreamErrorPayload,
)


FALLBACK_STREAM_MODEL_NAME = "deer-flow-chatbox-local"
logger = logging.getLogger(__name__)


async def stream_agent_reply_as_sse(
    agent: ChatAgent,
    message: str,
    thread_id: str,
    model_name: str | None,
    history_store: ChatHistoryStore,
) -> AsyncIterator[str]:
    """把 agent 内部流事件编码成 OpenAI 风格 SSE。

    使用场景：`/chat/stream` 路由已经拿到统一 `ChatAgent` 后调用。
    实现效果：消费 `agent.stream_invoke(...)` 产生的内部事件流，并把它们逐条转换成：
    - `delta.role = "assistant"` 的起始 chunk
    - `delta.content = ...` 的正文 chunk
    - `finish_reason = "stop"` 的结束 chunk
    - `data: [DONE]` 的结束标记

    参数如何传：
    - `agent`：实现了 `stream_invoke(...)` 的 chat agent。
    - `message`：当前这一轮用户输入的纯文本。
    - `thread_id`：当前会话 id。
    - `model_name`：写进外部 SSE chunk 的模型名；为空时使用稳定 fallback 名称。

    返回值如何被上层使用：
    - 返回 `AsyncIterator[str]`。
    - FastAPI 的 `StreamingResponse(...)` 会逐条消费这些已经编码好的 SSE 文本帧。

    为什么这里只做编码，不再决定回复来源：
    - 这样 SSE 层只关心对外协议，agent 层只关心内部流式语义。
    - 后面无论接 Claude、OpenAI 还是别的 provider，前端协议都不用变。
    """

    stream_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    safe_model_name = model_name or FALLBACK_STREAM_MODEL_NAME
    did_send_start = False
    streamed_text = ""

    async for event in agent.stream_invoke(message=message, thread_id=thread_id):
        if event.type == "start":
            if did_send_start:
                continue
            did_send_start = True
            yield encode_sse_data(
                build_openai_chunk(
                    stream_id=stream_id,
                    created=created,
                    model_name=safe_model_name,
                    delta=ChatCompletionDelta(role="assistant"),
                    finish_reason=None,
                ).model_dump_json(exclude_none=False)
            )
            continue

        if event.type == "delta":
            # 按约定 start 应该先于 delta 出现。
            # 这里额外做一次兜底，避免底层某个实现漏发 start 时前端协议直接坏掉。
            if not did_send_start:
                did_send_start = True
                yield encode_sse_data(
                    build_openai_chunk(
                        stream_id=stream_id,
                        created=created,
                        model_name=safe_model_name,
                        delta=ChatCompletionDelta(role="assistant"),
                        finish_reason=None,
                    ).model_dump_json(exclude_none=False)
                )

            if event.text:
                streamed_text += event.text
                yield encode_sse_data(
                    build_openai_chunk(
                        stream_id=stream_id,
                        created=created,
                        model_name=safe_model_name,
                        delta=ChatCompletionDelta(content=event.text),
                        finish_reason=None,
                    ).model_dump_json(exclude_none=False)
                )
            continue

        if event.type == "done":
            try:
                history_store.append_chat_exchange(
                    thread_id=thread_id,
                    user_message=message,
                    assistant_message=streamed_text,
                )
            except Exception:
                logger.exception("Failed to persist stream transcript thread_id=%s", thread_id)
                yield encode_sse_data(
                    ChatStreamErrorPayload(
                        detail="聊天记录保存失败，请稍后重试。",
                        thread_id=thread_id,
                    ).model_dump_json(),
                    event_name="error",
                )
                return

            if not did_send_start:
                did_send_start = True
                yield encode_sse_data(
                    build_openai_chunk(
                        stream_id=stream_id,
                        created=created,
                        model_name=safe_model_name,
                        delta=ChatCompletionDelta(role="assistant"),
                        finish_reason=None,
                    ).model_dump_json(exclude_none=False)
                )

            yield encode_sse_data(
                build_openai_chunk(
                    stream_id=stream_id,
                    created=created,
                    model_name=safe_model_name,
                    delta=ChatCompletionDelta(),
                    finish_reason="stop",
                ).model_dump_json(exclude_none=False)
            )
            yield encode_sse_done()
            return

        if event.type == "error":
            detail = event.detail or "Agent stream invoke failed"
            try:
                history_store.append_stream_failure(
                    thread_id=thread_id,
                    user_message=message,
                    partial_assistant_message=streamed_text,
                    error_detail=detail,
                )
            except Exception:
                logger.exception(
                    "Failed to persist failed stream transcript thread_id=%s",
                    thread_id,
                )
            yield encode_sse_data(
                ChatStreamErrorPayload(
                    detail=detail,
                    thread_id=event.thread_id,
                ).model_dump_json(),
                event_name="error",
            )
            return

    # 正常实现应该总会以 done 或 error 结束。
    # 如果底层流无声结束，这里明确返回一个 error 事件，避免前端一直等待。
    terminal_detail = "Agent stream ended without a terminal event."
    try:
        history_store.append_stream_failure(
            thread_id=thread_id,
            user_message=message,
            partial_assistant_message=streamed_text,
            error_detail=terminal_detail,
        )
    except Exception:
        logger.exception(
            "Failed to persist unterminated stream transcript thread_id=%s",
            thread_id,
        )
    yield encode_sse_data(
        ChatStreamErrorPayload(
            detail=terminal_detail,
            thread_id=thread_id,
        ).model_dump_json(),
        event_name="error",
    )


def build_openai_chunk(
    stream_id: str,
    created: int,
    model_name: str,
    delta: ChatCompletionDelta,
    finish_reason: str | None,
) -> ChatCompletionChunk:
    """构造一帧 OpenAI 风格的流式 chunk。

    使用场景：SSE 适配层需要把内部事件编码成前端熟悉的 OpenAI Chat Completions 结构时调用。
    实现效果：返回结构化的 `ChatCompletionChunk`，上层会把它序列化成 JSON 再包进 `data: ...`。

    参数如何传：
    - `stream_id`：同一条流内复用的 chunk id，通常形如 `chatcmpl-...`。
    - `created`：Unix 时间戳。
    - `model_name`：当前模型名。
    - `delta`：当前这帧携带的增量内容，通常是 `role` 或 `content`。
    - `finish_reason`：未结束时传 `None`，最后一帧传 `"stop"`。
    """

    return ChatCompletionChunk(
        id=stream_id,
        created=created,
        model=model_name,
        choices=[
            ChatCompletionChunkChoice(
                index=0,
                delta=delta,
                finish_reason=finish_reason,
            )
        ],
    )


def encode_sse_data(payload: str, event_name: str | None = None) -> str:
    """把一段 JSON 或文本包装成一帧 SSE。

    使用场景：SSE 适配层已经准备好一帧数据，需要输出为 `text/event-stream` 文本时调用。
    实现效果：返回符合 SSE 规范的字符串，例如：
    - `data: {...}\n\n`
    - `event: error\ndata: {...}\n\n`

    参数如何传：
    - `payload`：这一帧真正要发送的数据内容。
    - `event_name`：可选事件名。普通数据不传；错误场景传 `"error"`。

    返回值如何被上层使用：
    - 返回字符串。
    - `stream_agent_reply_as_sse(...)` 会把它直接 `yield` 给 `StreamingResponse(...)`。
    """

    lines: list[str] = []
    if event_name:
        lines.append(f"event: {event_name}")

    for line in payload.splitlines() or [payload]:
        lines.append(f"data: {line}")

    return "\n".join(lines) + "\n\n"


def encode_sse_done() -> str:
    """返回 OpenAI 风格的 `[DONE]` 流结束标记。

    使用场景：内部事件流发来 `done` 后调用。
    实现效果：返回 `data: [DONE]` 这条终止帧，前端会用它判断一次成功流式响应已经完整结束。
    """

    return encode_sse_data("[DONE]")
