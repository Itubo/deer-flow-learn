from typing import Literal

from pydantic import BaseModel, Field, field_validator


# POST /chat 接收的请求体。
# message 是用户输入内容，thread_id 是前端生成并传给后端的会话标识。
class ChatRequest(BaseModel):
    message: str = Field(..., description="用户消息内容")
    thread_id: str = Field(..., description="会话 thread id")

    # 使用场景：FastAPI 收到请求体并创建 ChatRequest 时自动调用。
    # 实现效果：去掉首尾空白，并在进入路由函数前拒绝空消息或空 thread_id。
    @field_validator("message", "thread_id")
    @classmethod
    def require_non_empty_text(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("value must not be empty")
        return trimmed


# 返回给前端 chatbox 的响应体。
# 这里保持和前端 ChatResponse 类型一致，避免前端为了后端改动而重复调整。
class ChatResponse(BaseModel):
    message: str
    thread_id: str
    role: Literal["assistant"] = "assistant"


class SessionMessage(BaseModel):
    """前端会话恢复接口使用的单条消息结构。

    使用场景：前端根据 session id 恢复完整消息列表时使用。
    实现效果：统一返回消息 id、角色、正文和显示时间，让前端直接复用现有消息列表渲染逻辑。
    """

    id: str
    role: Literal["assistant", "user"]
    content: str
    time: str


class SessionTranscriptResponse(BaseModel):
    """单个会话 transcript 的响应体。

    使用场景：前端点击侧边栏会话，或刷新页面后需要恢复该会话时使用。
    实现效果：把 thread_id 和完整消息数组一起返回，避免前端再额外拼装恢复数据。
    """

    thread_id: str
    messages: list[SessionMessage]


class ConversationSummaryResponse(BaseModel):
    """侧边栏单条会话摘要结构。

    使用场景：前端拉取会话列表时使用。
    实现效果：返回侧边栏最关心的标题、预览和显示时间，而不是把整段 transcript 都传过去。
    """

    id: str
    title: str
    preview: str
    time: str


class ConversationListResponse(BaseModel):
    """会话摘要列表响应体。

    使用场景：前端初始化侧边栏，或一轮聊天结束后刷新摘要列表时使用。
    实现效果：统一返回 conversations 数组，和前端当前的列表状态结构保持一致。
    """

    conversations: list[ConversationSummaryResponse]


class ChatCompletionDelta(BaseModel):
    """OpenAI 风格流式 chunk 中的增量内容。

    使用场景：后端把内部流事件编码成 OpenAI Chat Completions 风格 SSE 时使用。
    实现效果：统一描述本次 chunk 是“声明 assistant 角色”还是“追加一段 content 文本”。
    """

    role: Literal["assistant"] | None = None
    content: str | None = None


class ChatCompletionChunkChoice(BaseModel):
    """OpenAI 风格流式 chunk 中的单个 choice。

    使用场景：当前后端把一条助手回复拆成多个 SSE chunk 返回给前端时使用。
    实现效果：描述当前增量内容和是否已经结束，前端会从 `delta.content` 里逐步提取正文。
    """

    index: int
    delta: ChatCompletionDelta
    finish_reason: str | None = None


class ChatCompletionChunk(BaseModel):
    """OpenAI 风格的流式聊天 chunk。

    使用场景：`POST /chat/stream` 正常推送数据时使用。
    实现效果：把项目内部的流事件包装成前端熟悉的 OpenAI Chat Completions 流式结构。
    """

    id: str
    object: Literal["chat.completion.chunk"] = "chat.completion.chunk"
    created: int
    model: str
    choices: list[ChatCompletionChunkChoice]


class ChatStreamErrorPayload(BaseModel):
    """SSE 错误事件的负载结构。

    使用场景：流式响应已经开始，但中途出现异常时使用。
    实现效果：把错误信息和 thread_id 一起返回给前端，方便前端在当前会话里展示错误原因。
    """

    detail: str
    thread_id: str
