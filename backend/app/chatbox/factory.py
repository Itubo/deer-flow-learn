"""chatbox 工厂层。

这个文件只负责决定“当前应该实例化哪一种 agent”，不负责具体聊天流程。
把选择逻辑放在工厂层后，FastAPI 路由层只需要拿一个统一的 `ChatAgent` 来调用。
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from .agents.deepagents import DeepAgentsChatAgent
from .agents.langgraph import LangGraphChatAgent
from .agents.local import LocalChatAgent
from .agents.protocol import ChatAgent
from .config import ProviderEnvSpec, load_chatbox_config


@dataclass
class AgentFactory:
    """集中管理 agent 创建逻辑。

    使用场景：应用启动时创建一次，FastAPI 路由处理请求时复用它。
    实现效果：把“应该使用哪种 agent”这个决定收口到工厂层，避免路由层知道太多实现细节。
    """

    provider_specs: Mapping[str, ProviderEnvSpec] | None = None
    _agent: ChatAgent | None = field(default=None, init=False)

    # 使用场景：每次处理 /chat 请求前调用。
    # 实现效果：首次调用时创建 agent，后续直接复用，减少重复初始化 LangGraph、DeepAgents 或模型对象的开销。
    def get_agent(self) -> ChatAgent:
        if self._agent is None:
            self._agent = create_chat_agent(self.provider_specs)
        return self._agent

    # 使用场景：健康检查接口需要告诉前端或开发者当前后端采用了什么模式时调用。
    # 实现效果：返回当前环境配置和已经实例化的 agent 类型，方便排查“为什么没有走真实模型”这类问题。
    def describe(self) -> dict[str, Any]:
        config = load_chatbox_config(self.provider_specs)
        return {
            "agent_mode": config.agent_mode,
            "llm_model": config.model or None,
            "llm_provider": config.model_provider,
            "active_agent": type(self._agent).__name__ if self._agent else None,
        }


def create_chat_agent(
    provider_specs: Mapping[str, ProviderEnvSpec] | None = None,
) -> ChatAgent:
    """创建当前环境可用的 chat agent。

    使用场景：AgentFactory 首次需要实例化 agent 时调用。
    实现效果：优先按环境变量尝试 DeepAgents；失败或未配置时退回 LangGraph；最后再退回本地 fallback。
    """

    config = load_chatbox_config(provider_specs)

    if config.agent_mode == "deepagents":
        if not config.model:
            # DeepAgents 当前要求先有真实模型。
            # 如果模型都没配，就直接提醒并回退，避免用户误以为自己已经在跑 deep agent。
            print("DeepAgents 模式未配置 DEER_FLOW_LLM_MODEL，改用 LangGraph MVP。")
        else:
            try:
                return DeepAgentsChatAgent(config)
            except Exception as exc:
                # DeepAgents 是增强模式，不应该阻塞整个后端启动。
                # 初始化失败时退回 LangGraph，能让前端至少继续可聊。
                print(f"DeepAgents 初始化失败，改用 LangGraph MVP：{exc}")

    try:
        return LangGraphChatAgent(config)
    except Exception as exc:
        # LangGraph 也失败后，再退到最简单的本地 agent。
        # 这样最差也还能验证 `/chat` 契约和 thread_id 记忆链路。
        print(f"LangGraph 初始化失败，改用本地 fallback：{exc}")
        return LocalChatAgent()
