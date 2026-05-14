"""chatbox 纯工具函数层。

这个文件只处理消息结构解析、内容提取和简单统计，不依赖具体 agent 实现。
把这些小工具抽出来后，agent 文件会更专注于“流程编排”，而不是充满 dict / BaseMessage 的兼容判断。
"""

from typing import Any


def get_message_role(message: Any) -> str:
    """读取不同消息格式里的角色字段。

    使用场景：本地 fallback、LangGraph 和 DeepAgents 都可能产生不同消息对象时调用。
    实现效果：统一把 role 或 type 转成小写字符串，减少上层分支判断。
    """

    # LangChain 的消息对象和普通 dict 在属性访问方式上不一样。
    # 这里统一兼容两种读取方式，后面的函数就不需要重复写判断。
    if isinstance(message, dict):
        role = message.get("role") or message.get("type") or ""
        return str(role).lower()

    role = getattr(message, "role", None) or getattr(message, "type", None) or ""
    return str(role).lower()


def get_message_content(message: Any) -> str:
    """读取不同消息格式里的文本内容。

    使用场景：需要把 LangChain BaseMessage 或普通 dict 转成前端可显示字符串时调用。
    实现效果：优先读取 content 字段；遇到复杂结构时退回字符串，保证接口始终可展示。
    """

    if isinstance(message, dict):
        return stringify_message_content(message.get("content", ""))

    return stringify_message_content(getattr(message, "content", ""))


def extract_last_user_message(messages: list[Any]) -> str:
    """提取最后一条用户消息。

    使用场景：没有真实模型时，LangGraph 的模型节点需要知道本轮用户输入了什么。
    实现效果：兼容 dict 和 BaseMessage；找不到用户消息时返回空字符串，避免节点直接报错。
    """

    # 倒序查找可以最快拿到“本轮最后一个用户输入”，不用先过滤再取最后一个。
    for item in reversed(messages):
        if get_message_role(item) in {"user", "human"}:
            return get_message_content(item)
    return ""


def extract_last_assistant_message(messages: list[Any]) -> str:
    """提取最后一条助手消息。

    使用场景：LangGraph 或 DeepAgents 执行完成后，路由层只需要最终可展示文本时调用。
    实现效果：兼容 dict、AIMessage 和其他 BaseMessage；没有助手消息时返回友好的兜底提示。
    """

    for item in reversed(messages):
        if get_message_role(item) in {"assistant", "ai"}:
            return get_message_content(item)
    return "当前 agent 已经完成处理，但没有返回可展示的助手消息。"


def count_user_messages(messages: list[Any]) -> int:
    """统计历史消息里的用户轮次数。

    使用场景：本地 fallback 需要证明 thread_id 记忆已经生效时调用。
    实现效果：兼容多种消息格式，只统计 user 或 human 角色消息的数量。
    """

    return sum(
        1 for item in messages if get_message_role(item) in {"user", "human"}
    )


def stringify_message_content(content: Any) -> str:
    """把消息内容统一转换成字符串。

    使用场景：部分模型或工具调用返回的 content 不是纯字符串时调用。
    实现效果：把列表、多段文本或其他对象都整理成稳定字符串，避免接口因为类型差异报错。
    """

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            # 某些模型会把 content 返回成结构化片段列表。
            # 这里优先提取常见的 text 字段，保证最后仍能拼成可展示文本。
            if isinstance(item, dict) and "text" in item:
                parts.append(str(item["text"]))
            else:
                parts.append(str(item))
        return "\n".join(parts)

    return str(content)
