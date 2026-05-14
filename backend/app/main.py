import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from .chatbox.factory import AgentFactory
from .chatbox.history_store import ChatHistoryStore
from .chatbox.infrastructure import create_memory_checkpointer
from .chatbox.streaming import stream_agent_reply_as_sse
from .schemas import (
    ChatRequest,
    ChatResponse,
    ConversationListResponse,
    ConversationSummaryResponse,
    SessionMessage,
    SessionTranscriptResponse,
)


logger = logging.getLogger(__name__)

# FastAPI 应用实例。
app = FastAPI(title="Deer Flow Demo API")

# 允许本地 Next.js 前端直接调用后端接口。
# 当前前端开发服务器通常是 3000；如果 3000 被占用，Next.js 往往会切到 3001。
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 使用场景：应用启动后由各个路由共享同一个工厂实例。
# 实现效果：避免每次请求都重新创建 LangGraph、DeepAgents 或模型对象，减少初始化开销。
agent_factory = AgentFactory()
# 使用场景：聊天接口成功返回后，以及前端侧边栏/恢复接口读取历史时共享。
# 实现效果：让前端 transcript 和 agent 内部记忆共用同一个 `InMemorySaver` 进程内存仓库。
history_store = ChatHistoryStore(create_memory_checkpointer())


@app.get("/health")
def health_check() -> dict[str, object]:
    """返回后端当前健康状态和 agent 运行摘要。

    使用场景：本地联调前，先确认后端服务是否启动，以及当前准备使用哪种 agent 模式。
    实现效果：除了返回 status=ok，还会附带当前模式、模型名和已实例化的 agent 类型，方便排查配置问题。
    """

    return {"status": "ok", **agent_factory.describe()}


@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    """处理前端 chatbox 发送的聊天请求。

    使用场景：前端输入框提交后，会把 message 和 thread_id 通过 POST /chat 发到这里。
    实现效果：把 HTTP 请求转交给 agent 服务层处理，再把最终 assistant 回复转换成前端需要的响应结构。
    """

    try:
        agent = agent_factory.get_agent()
        reply = agent.invoke(message=request.message, thread_id=request.thread_id)
        history_store.append_chat_exchange(
            thread_id=request.thread_id,
            user_message=request.message,
            assistant_message=reply.message,
        )
    except Exception as exc:
        # 这里显式记录 thread_id，方便排查“某个会话为什么失败了”。
        # 路由层只返回统一错误，具体堆栈留在后端日志里看。
        logger.exception("Chat invoke failed for thread_id=%s", request.thread_id)
        raise HTTPException(status_code=500, detail="Agent invocation failed") from exc

    logger.info(
        "Processed chat request thread_id=%s message=%s",
        request.thread_id,
        request.message,
    )

    return ChatResponse(
        thread_id=reply.thread_id,
        message=reply.message,
    )


@app.post("/chat/stream")
def chat_stream(request: ChatRequest) -> StreamingResponse:
    """以 SSE 协议流式返回助手回复。

    使用场景：前端 chatbox 需要在消息生成过程中逐步显示文本，而不是等完整回复后一次性渲染时调用。
    实现效果：保持现有 `POST /chat` 不变，同时额外提供 `text/event-stream` 接口，让前端逐帧消费 OpenAI 风格 chunk。

    为什么路由层本身不再负责切块：
    - 文本到底是“真实 token 流”还是“同步回复后的 fallback 分块”，这是 agent 层自己的实现细节。
    - 路由层只负责拿到统一 `ChatAgent`，消费它的 `stream_invoke(...)`，再编码成 SSE 返回。
    - 这样 SSE 对外协议和 agent 内部实现就解耦了，后续接别的模型时前端协议不需要改。
    """

    try:
        agent = agent_factory.get_agent()
    except Exception as exc:
        logger.exception(
            "Chat stream agent initialization failed for thread_id=%s",
            request.thread_id,
        )
        raise HTTPException(status_code=500, detail="Agent invocation failed") from exc

    stream_model_name = agent_factory.describe().get("llm_model") or None
    logger.info(
        "Processed streaming chat request thread_id=%s message=%s",
        request.thread_id,
        request.message,
    )
    return StreamingResponse(
        stream_agent_reply_as_sse(
            agent=agent,
            message=request.message,
            thread_id=request.thread_id,
            model_name=stream_model_name,
            history_store=history_store,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/chat/sessions", response_model=ConversationListResponse)
def list_chat_sessions() -> ConversationListResponse:
    """返回当前后端内存中的会话摘要列表。

    使用场景：前端初始化侧边栏，或一轮聊天结束后需要刷新会话列表时调用。
    实现效果：从共享 `InMemorySaver` 里读取所有 transcript，并转换成适合侧边栏渲染的摘要结构。
    """

    conversations = history_store.list_conversations()
    return ConversationListResponse(
        conversations=[
            ConversationSummaryResponse(
                id=conversation.id,
                title=conversation.title,
                preview=conversation.preview,
                time=conversation.time,
            )
            for conversation in conversations
        ]
    )


@app.get("/chat/sessions/{thread_id}", response_model=SessionTranscriptResponse)
def get_chat_session(thread_id: str) -> SessionTranscriptResponse:
    """返回指定会话的完整聊天记录。

    使用场景：前端地址栏里带了 `?session=...`，或用户点击侧边栏某个会话需要恢复时调用。
    实现效果：从后端 `InMemorySaver` transcript 仓库里读取该会话的完整消息数组；找不到时返回 404。
    """

    transcript = history_store.get_transcript(thread_id)
    if not transcript.messages:
        raise HTTPException(status_code=404, detail="Session not found")

    return SessionTranscriptResponse(
        thread_id=transcript.thread_id,
        messages=[
            SessionMessage(
                id=message["id"],
                role=message["role"],
                content=message["content"],
                time=message["time"],
            )
            for message in transcript.messages
        ],
    )
