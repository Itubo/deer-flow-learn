"""chatbox 跨层共享的数据模型。

这个文件里的类型会同时被工厂层、agent 层和基础设施层引用。
把公共模型集中到一个文件里，能避免不同层各自定义近似但不完全相同的数据结构。
"""

from dataclasses import dataclass
from typing import Literal

from langgraph.graph import MessagesState


@dataclass(frozen=True)
class AgentReply:
    """agent 层返回给路由层的统一结果。

    使用场景：三种 agent 实现都要把最终回复交回 FastAPI 路由层时使用。
    实现效果：统一返回 `message` 和 `thread_id`，避免路由层知道不同 agent 的内部细节。
    """

    message: str
    thread_id: str


@dataclass(frozen=True)
class AgentStreamEvent:
    """agent 层内部使用的流式事件协议。

    使用场景：`/chat/stream` 需要逐步输出回复时，各种 agent 都通过这个统一结构向上层报告“流式过程发生了什么”。
    实现效果：把不同实现的流式过程统一成一套内部语义事件，SSE 适配层只需要消费这些事件，不必知道底层是 Local、LangGraph 还是 DeepAgents。

    字段语义：
    - `type="start"`：表示 assistant 已经开始回复，但这一帧不带正文。
    - `type="delta"`：表示新增了一段正文文本，新增内容写在 `text`。
    - `type="done"`：表示本轮 assistant 回复已经正常结束。
    - `type="error"`：表示本轮流式执行失败，错误原因写在 `detail`。

    为什么这样设计：
    - 这是 agent 层内部协议，不是前端协议。
    - 前端最终看到的仍然是 OpenAI 风格 SSE chunk。
    - 先把内部语义固定住，后面接入 Claude、OpenAI 或其他 provider 时，不需要改前端消费方式。
    """

    type: Literal["start", "delta", "done", "error"]
    thread_id: str
    text: str | None = None
    detail: str | None = None


class ChatboxState(MessagesState):
    """LangGraph 状态图里流转的最小状态结构。

    使用场景：LangGraph 在节点之间传递对话历史时自动使用。
    实现效果：当前只保存 `messages`，后续要扩展用户信息、工具中间结果或检索结果时可以继续往这里加字段。
    """

    # 这里故意直接继承 LangGraph 自带的 MessagesState。
    # 对初学者来说，可以把它理解成“已经帮你定义好 messages 字段的基础状态类”。
