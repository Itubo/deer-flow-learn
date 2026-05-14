"""chatbox 聊天记录仓库层。

这个文件负责把“前端真正需要恢复和展示的聊天记录”保存到 `InMemorySaver`。
它不会替代 LangGraph / DeepAgents 自己的内部记忆逻辑，而是额外维护一份更稳定、面向 UI 的 transcript。
这样侧边栏和会话恢复都不用再依赖浏览器 `localStorage`。
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph


UI_SESSION_THREAD_PREFIX = "ui-session::"
MAX_CONVERSATION_TITLE_LENGTH = 20


class StoredTranscriptMessage(TypedDict):
    """保存在后端 transcript 里的单条消息结构。"""

    id: str
    role: Literal["assistant", "user"]
    content: str
    time: str


class TranscriptState(TypedDict):
    """保存在 `InMemorySaver` 里的前端会话状态。"""

    messages: list[StoredTranscriptMessage]
    updated_at: str


@dataclass(frozen=True)
class ConversationSummary:
    """侧边栏会话摘要。"""

    id: str
    title: str
    preview: str
    time: str


@dataclass(frozen=True)
class ConversationTranscript:
    """单个会话的完整 transcript。"""

    thread_id: str
    messages: list[StoredTranscriptMessage]
    updated_at: str


# 使用场景：`ChatHistoryStore` 每次把最新 transcript 写回 `InMemorySaver` 时调用。
# 实现效果：这里不做额外业务计算，只把已经整理好的状态原样返回，让 StateGraph 负责持久化。
def persist_transcript_state(state: TranscriptState) -> TranscriptState:
    return state


def build_transcript_store_app(checkpointer: InMemorySaver):
    """构建 transcript 持久化图。

    使用场景：后端需要把前端可恢复的会话消息落到 `InMemorySaver` 时调用。
    实现效果：返回一个最小可用的 StateGraph runnable；每次 invoke 时都会把最新完整 transcript 写成该线程的最新 checkpoint。

    传参方式：
    - `checkpointer`：传入共享的 `InMemorySaver` 实例。

    返回结果：
    - 返回一个支持 `.invoke(state, config)` 的 runnable。
    - 上层会把整理好的 `messages` 和 `updated_at` 作为完整状态写进去。
    """

    builder = StateGraph(TranscriptState)
    builder.add_node("persist_transcript", persist_transcript_state)
    builder.add_edge(START, "persist_transcript")
    builder.add_edge("persist_transcript", END)
    return builder.compile(checkpointer=checkpointer)


class ChatHistoryStore:
    """基于 `InMemorySaver` 的聊天记录仓库。

    使用场景：聊天接口在生成最终回复后调用；侧边栏和会话恢复接口读取历史时也调用。
    实现效果：把“前端展示需要的数据”统一保存成完整 transcript，并提供“按会话读取”和“列出所有会话摘要”两种查询能力。
    """

    def __init__(self, checkpointer: InMemorySaver) -> None:
        self._checkpointer = checkpointer
        self._transcript_app = build_transcript_store_app(checkpointer)

    # 使用场景：普通 `/chat` 请求成功拿到助手最终回复后调用。
    # 实现效果：把本轮用户消息和助手消息一起追加到指定会话 transcript 中。
    def append_chat_exchange(
        self,
        thread_id: str,
        user_message: str,
        assistant_message: str,
    ) -> ConversationTranscript:
        return self.append_messages(
            thread_id,
            [
                ("user", user_message),
                ("assistant", assistant_message),
            ],
        )

    # 使用场景：流式请求中途失败时调用。
    # 实现效果：保留已经成功流出的正文片段，并额外补一条错误提示消息，让刷新恢复后的页面也能看出这轮为什么中断。
    def append_stream_failure(
        self,
        thread_id: str,
        user_message: str,
        partial_assistant_message: str,
        error_detail: str,
    ) -> ConversationTranscript:
        messages_to_append: list[tuple[Literal["assistant", "user"], str]] = [
            ("user", user_message),
        ]
        if partial_assistant_message.strip():
            messages_to_append.append(("assistant", partial_assistant_message))

        error_prefix = (
            "流式输出中断："
            if partial_assistant_message.strip()
            else "请求失败："
        )
        messages_to_append.append(("assistant", error_prefix + error_detail))
        return self.append_messages(thread_id, messages_to_append)

    # 使用场景：路由层已经整理好一批要落盘的消息片段时调用。
    # 实现效果：读取当前 transcript，依次追加消息对象，并把完整新状态写回 `InMemorySaver`。
    def append_messages(
        self,
        thread_id: str,
        messages_to_append: list[tuple[Literal["assistant", "user"], str]],
    ) -> ConversationTranscript:
        current = self.get_transcript(thread_id)
        next_messages = list(current.messages)
        for role, content in messages_to_append:
            normalized_content = content.strip()
            if not normalized_content:
                continue
            next_messages.append(
                self._build_stored_message(role=role, content=normalized_content)
            )

        updated_at = self._current_timestamp()
        self._transcript_app.invoke(
            {
                "messages": next_messages,
                "updated_at": updated_at,
            },
            {"configurable": {"thread_id": self._build_ui_thread_id(thread_id)}},
        )
        return ConversationTranscript(
            thread_id=thread_id,
            messages=next_messages,
            updated_at=updated_at,
        )

    # 使用场景：前端点击某个会话，或页面刷新后需要恢复该会话消息时调用。
    # 实现效果：返回该会话当前保存的完整消息数组；如果会话不存在，就返回空 transcript 供上层决定是否抛 404。
    def get_transcript(self, thread_id: str) -> ConversationTranscript:
        checkpoint = self._checkpointer.get_tuple(
            {"configurable": {"thread_id": self._build_ui_thread_id(thread_id)}}
        )
        if checkpoint is None:
            return ConversationTranscript(
                thread_id=thread_id,
                messages=[],
                updated_at="",
            )

        channel_values = checkpoint.checkpoint.get("channel_values", {})
        if not isinstance(channel_values, dict):
            return ConversationTranscript(
                thread_id=thread_id,
                messages=[],
                updated_at="",
            )

        messages = self._coerce_stored_messages(channel_values.get("messages"))
        updated_at = channel_values.get("updated_at")
        if not isinstance(updated_at, str):
            updated_at = str(checkpoint.checkpoint.get("ts", ""))

        return ConversationTranscript(
            thread_id=thread_id,
            messages=messages,
            updated_at=updated_at,
        )

    # 使用场景：前端侧边栏初始化，或一轮聊天结束后需要刷新会话摘要列表时调用。
    # 实现效果：遍历所有 transcript 线程，抽取每个会话的最新 checkpoint，并按最近更新时间倒序返回摘要列表。
    def list_conversations(self) -> list[ConversationSummary]:
        latest_transcripts_by_thread: dict[str, ConversationTranscript] = {}

        for checkpoint in self._checkpointer.list(None):
            stored_thread_id = checkpoint.config["configurable"]["thread_id"]
            if not stored_thread_id.startswith(UI_SESSION_THREAD_PREFIX):
                continue
            if stored_thread_id in latest_transcripts_by_thread:
                continue

            thread_id = self._strip_ui_thread_prefix(stored_thread_id)
            transcript = self.get_transcript(thread_id)
            if not transcript.messages:
                continue
            latest_transcripts_by_thread[stored_thread_id] = transcript

        ordered_transcripts = sorted(
            latest_transcripts_by_thread.values(),
            key=lambda item: item.updated_at,
            reverse=True,
        )
        return [
            self._build_conversation_summary(transcript)
            for transcript in ordered_transcripts
        ]

    # 使用场景：路由层需要判断“这个会话到底有没有可恢复的聊天记录”时调用。
    # 实现效果：有消息就返回 True，没有消息就返回 False，避免上层自己重复判断空列表。
    def has_transcript(self, thread_id: str) -> bool:
        return bool(self.get_transcript(thread_id).messages)

    # 使用场景：测试或内部辅助逻辑需要删除某个会话记录时调用。
    # 实现效果：只删除 transcript 命名空间下的 UI 记录，不影响 agent 自己按原 thread_id 保存的上下文记忆。
    def delete_transcript(self, thread_id: str) -> None:
        self._checkpointer.delete_thread(self._build_ui_thread_id(thread_id))

    # 使用场景：当前仓库准备把消息写成 transcript 时调用。
    # 实现效果：生成前端可直接渲染的消息对象，包含稳定 id、角色、正文和显示时间。
    def _build_stored_message(
        self,
        role: Literal["assistant", "user"],
        content: str,
    ) -> StoredTranscriptMessage:
        return {
            "id": f"{role}-{uuid.uuid4().hex}",
            "role": role,
            "content": content,
            "time": datetime.now().strftime("%H:%M"),
        }

    # 使用场景：从 `InMemorySaver` 取回 transcript 原始数据后调用。
    # 实现效果：只保留结构正确的消息项，避免历史数据被异常对象污染前端页面。
    def _coerce_stored_messages(self, value: Any) -> list[StoredTranscriptMessage]:
        if not isinstance(value, list):
            return []

        messages: list[StoredTranscriptMessage] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            if role not in {"assistant", "user"}:
                continue

            message_id = item.get("id")
            content = item.get("content")
            message_time = item.get("time")
            if not all(
                isinstance(field, str)
                for field in (message_id, content, message_time)
            ):
                continue

            messages.append(
                {
                    "id": message_id,
                    "role": role,
                    "content": content,
                    "time": message_time,
                }
            )

        return messages

    # 使用场景：侧边栏需要把完整 transcript 压缩成一条摘要时调用。
    # 实现效果：根据第一条用户消息生成标题，根据最后一条消息生成预览，并保留最后显示时间。
    def _build_conversation_summary(
        self,
        transcript: ConversationTranscript,
    ) -> ConversationSummary:
        first_user_message = next(
            (
                message
                for message in transcript.messages
                if message["role"] == "user"
            ),
            None,
        )
        last_message = transcript.messages[-1]

        title_source = (
            first_user_message["content"] if first_user_message else "新会话"
        )
        title = self._truncate_title(title_source)

        return ConversationSummary(
            id=transcript.thread_id,
            title=title,
            preview=last_message["content"] or "开始新的对话",
            time=last_message["time"],
        )

    # 使用场景：会话第一条用户消息过长，准备显示到侧边栏标题时调用。
    # 实现效果：把标题截断到和前端旧逻辑一致的 20 个字符，避免侧边栏被超长文本撑坏。
    def _truncate_title(self, text: str) -> str:
        return (
            text
            if len(text) <= MAX_CONVERSATION_TITLE_LENGTH
            else text[:MAX_CONVERSATION_TITLE_LENGTH] + "..."
        )

    # 使用场景：准备把 UI transcript 写进共享 `InMemorySaver` 时调用。
    # 实现效果：给原始会话 id 加上前缀，避免和 LangGraph / DeepAgents 自己的 thread checkpoint 混在一起。
    def _build_ui_thread_id(self, thread_id: str) -> str:
        return UI_SESSION_THREAD_PREFIX + thread_id

    # 使用场景：遍历共享 `InMemorySaver` 时拿到了 UI transcript 专用 thread id，需要还原成前端原始会话 id 时调用。
    # 实现效果：去掉统一前缀，返回前端熟悉的 thread id。
    def _strip_ui_thread_prefix(self, stored_thread_id: str) -> str:
        return stored_thread_id.removeprefix(UI_SESSION_THREAD_PREFIX)

    # 使用场景：每次 transcript 有变化并准备重新排序侧边栏时调用。
    # 实现效果：生成统一的 UTC 时间戳字符串，便于后续按字符串直接做倒序比较。
    def _current_timestamp(self) -> str:
        return datetime.now(timezone.utc).isoformat()
