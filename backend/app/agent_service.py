"""兼容入口。

这个文件保留旧的导入路径，避免其他模块还在 `from app.agent_service import ...` 时立刻失效。
新的实现已经迁移到 `app.chatbox` 包里，这里只做转发，不再承载真实业务逻辑。
"""

from .chatbox.agents.deepagents import DeepAgentsChatAgent, build_deepagents_app
from .chatbox.agents.langgraph import LangGraphChatAgent, build_langgraph_app
from .chatbox.agents.local import LocalChatAgent, build_local_reply
from .chatbox.agents.protocol import ChatAgent
from .chatbox.config import ChatboxConfig, ProviderEnvSpec, load_chatbox_config
from .chatbox.factory import AgentFactory, create_chat_agent
from .chatbox.models import AgentReply, AgentStreamEvent, ChatboxState
from .chatbox.infrastructure import (
    build_chat_model,
    create_memory_checkpointer,
    stream_runnable_app_events,
    stream_text_as_events,
)
from .chatbox.streaming import stream_agent_reply_as_sse
from .chatbox.tools import build_chatbox_tools
from .chatbox.utils import (
    count_user_messages,
    extract_last_assistant_message,
    extract_last_user_message,
    get_message_content,
    get_message_role,
    stringify_message_content,
)

__all__ = [
    "AgentFactory",
    "AgentReply",
    "AgentStreamEvent",
    "ChatAgent",
    "ChatboxConfig",
    "ProviderEnvSpec",
    "ChatboxState",
    "DeepAgentsChatAgent",
    "LangGraphChatAgent",
    "LocalChatAgent",
    "build_chat_model",
    "build_chatbox_tools",
    "build_deepagents_app",
    "build_langgraph_app",
    "build_local_reply",
    "count_user_messages",
    "create_chat_agent",
    "create_memory_checkpointer",
    "stream_runnable_app_events",
    "stream_text_as_events",
    "extract_last_assistant_message",
    "extract_last_user_message",
    "get_message_content",
    "get_message_role",
    "load_chatbox_config",
    "stream_agent_reply_as_sse",
    "stringify_message_content",
]
