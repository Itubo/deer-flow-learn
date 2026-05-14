"""chatbox 配置层。

这个文件只负责读取环境变量，并把分散的配置整理成一个结构化对象。
现在这里还额外承担一件事：统一加载 `backend/.env`。
这样工厂层和 agent 层都不需要自己到处读取 `os.getenv(...)` 或手动处理 dotenv，职责会更清楚。
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
import os
from pathlib import Path

from dotenv import load_dotenv


DEFAULT_AGENT_MODE = "langgraph"
DEFAULT_LLM_PROVIDER = "openai"
# 这里统一保存系统提示词，避免 LangGraph 和 DeepAgents 各自维护一份。
# 后续如果要按租户、角色或场景切换 prompt，也可以从这里继续扩展成配置项。
SYSTEM_PROMPT = """你是 Deer Flow Demo 的后端聊天助手。
你需要始终使用中文回答，表达尽量清晰、简洁，并且适合初学者理解。
如果用户问题涉及实时信息、新闻、最新版本、价格、法规、近期事件或其他可能变化的事实，并且可用工具里提供了 web_search，你应该先调用搜索工具再回答。
使用搜索结果回答时，必须在答案中列出来源链接；如果搜索失败或结果不足，要明确说明不能确定，不要编造。
"""


@dataclass(frozen=True)
class ProviderEnvSpec:
    """描述某个模型 provider 的环境变量映射规则。

    使用场景：`load_chatbox_config(...)` 需要根据 provider 名字决定去读哪些环境变量时使用。
    实现效果：把“API key 叫什幺、base URL 叫什幺、额外参数从哪读”这些差异抽象成结构化配置。

    参数包含的属性：
    - `api_key_env_names`：按优先级排列的 API key 环境变量名。
    - `base_url_env_names`：按优先级排列的 base URL 环境变量名。
    - `extra_option_env_names`：额外模型参数的环境变量映射，键是传给模型的参数名，值是按优先级排列的环境变量名元组。
    """

    api_key_env_names: tuple[str, ...] = ()
    base_url_env_names: tuple[str, ...] = ()
    extra_option_env_names: dict[str, tuple[str, ...]] = field(default_factory=dict)


DEFAULT_PROVIDER_SPECS: dict[str, ProviderEnvSpec] = {
    "openai": ProviderEnvSpec(
        api_key_env_names=("DEER_FLOW_OPENAI_API_KEY", "OPENAI_API_KEY"),
        base_url_env_names=("DEER_FLOW_OPENAI_BASE_URL", "OPENAI_BASE_URL"),
    ),
    "anthropic": ProviderEnvSpec(
        api_key_env_names=("DEER_FLOW_ANTHROPIC_API_KEY", "ANTHROPIC_API_KEY"),
        base_url_env_names=("DEER_FLOW_ANTHROPIC_BASE_URL", "ANTHROPIC_BASE_URL"),
    ),
}


@dataclass(frozen=True)
class ChatboxConfig:
    """保存 chatbox 模块的运行配置。

    使用场景：工厂层决定创建哪种 agent 前调用。
    实现效果：把分散在环境变量里的配置项整理成结构化对象，后续函数不需要自己重复读环境变量。
    """

    agent_mode: str
    model: str
    model_provider: str
    temperature: float
    api_key: str | None
    base_url: str | None
    provider_options: dict[str, str]


def load_chatbox_config(
    provider_specs: Mapping[str, ProviderEnvSpec] | None = None,
) -> ChatboxConfig:
    """读取当前 chatbox 的运行配置。

    使用场景：应用启动后首次创建 agent，或者健康检查需要展示当前配置时调用。
    实现效果：先自动加载 `backend/.env`，再统一返回 agent 模式、模型名、供应商和 provider-agnostic 模型配置，减少后续分支判断。

    传参方式：
    - `provider_specs` 可以不传；不传时默认使用内置的 `DEFAULT_PROVIDER_SPECS`。
    - `provider_specs` 也可以传入一个映射对象，键是 provider 名称，值是 `ProviderEnvSpec`。

    参数包含的属性：
    - `provider_specs["openai"]`、`provider_specs["anthropic"]` 这类值，决定当前 provider 应该去读哪些 key/base URL 环境变量。
    - 如果 `provider_specs` 中还定义了 `extra_option_env_names`，这里也会一并解析成 `provider_options` 返回给上层。

    返回结果：
    - 返回 `ChatboxConfig`。
    - 其中 `api_key`、`base_url`、`provider_options` 已经统一成与平台无关的字段，上层不需要再关心环境变量原名。
    """

    _load_backend_dotenv()

    # temperature 最终需要是 float。
    # 这里先做一次字符串清洗，再做类型转换，避免环境变量为空字符串时直接抛错。
    raw_temperature = os.getenv("DEER_FLOW_LLM_TEMPERATURE", "0").strip() or "0"
    try:
        temperature = float(raw_temperature)
    except ValueError:
        # 当前项目是学习型 MVP。
        # 与其因为温度配置写错而启动失败，不如回退到 0.0，让后端先可用。
        temperature = 0.0

    specs = provider_specs if provider_specs is not None else DEFAULT_PROVIDER_SPECS
    model_provider = os.getenv(
        "DEER_FLOW_LLM_PROVIDER",
        DEFAULT_LLM_PROVIDER,
    ).strip().lower()
    provider_spec = specs.get(model_provider, ProviderEnvSpec())

    return ChatboxConfig(
        agent_mode=os.getenv("DEER_FLOW_AGENT_MODE", DEFAULT_AGENT_MODE).strip().lower(),
        model=os.getenv("DEER_FLOW_LLM_MODEL", "").strip(),
        model_provider=model_provider,
        temperature=temperature,
        api_key=_pick_first_non_empty_env(*provider_spec.api_key_env_names),
        base_url=_pick_first_non_empty_env(*provider_spec.base_url_env_names),
        provider_options=_load_provider_options(provider_spec),
    )


def _resolve_backend_dotenv_path() -> Path:
    """定位后端 `.env` 文件的绝对路径。

    使用场景：配置层准备自动加载 `backend/.env` 时调用。
    实现效果：稳定返回仓库内 `backend/.env` 的绝对路径，避免不同启动目录下路径解析不一致。

    返回结果：
    - 返回 `Path` 对象。
    - 当前项目里，这个路径固定指向 `backend/.env`。
    """

    return Path(__file__).resolve().parent.parent.parent / ".env"


def _load_backend_dotenv() -> None:
    """加载 `backend/.env` 到当前进程环境变量。

    使用场景：任何后端入口第一次读取 chatbox 配置时调用。
    实现效果：把 `backend/.env` 中的键值对注入 `os.environ`，让后续 `os.getenv(...)` 可以直接读取。

    覆盖规则：
    - 固定读取 `backend/.env`。
    - `override=False`，所以如果系统环境变量里已经有同名键，就保留系统环境变量，不会被 `.env` 覆盖。

    为什么把这件事放在配置层：
    - `python run.py`、单元测试、`app.main` 导入链路都会经过配置层。
    - 统一放在这里后，不需要每个入口各自重复写 `load_dotenv(...)`。
    """

    load_dotenv(
        dotenv_path=_resolve_backend_dotenv_path(),
        override=False,
    )


def _pick_first_non_empty_env(*names: str) -> str | None:
    """按顺序读取第一个非空环境变量值。

    使用场景：项目专用环境变量和通用环境变量都可能存在时调用。
    实现效果：优先读取带项目名前缀的变量，不存在时再回退到通用变量。
    """

    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return None


def _load_provider_options(spec: ProviderEnvSpec) -> dict[str, str]:
    """读取 provider 专属的额外参数。

    使用场景：某些 provider 除了 key 和 base URL 之外，还需要额外模型参数时调用。
    实现效果：把 `ProviderEnvSpec.extra_option_env_names` 里定义的环境变量解析成统一字典，交给模型构建层透传。

    传参方式：
    - `spec` 需要传入一个 `ProviderEnvSpec`。

    参数包含的属性：
    - `spec.extra_option_env_names`：键是模型参数名，值是对应环境变量名元组。
      例如：`{"region": ("DEER_FLOW_REGION", "PROVIDER_REGION")}`。

    返回结果：
    - 返回 `dict[str, str]`。
    - 字典中的键会作为模型初始化参数名，值是从环境变量里读到的实际字符串。
    """

    provider_options: dict[str, str] = {}
    for option_name, env_names in spec.extra_option_env_names.items():
        value = _pick_first_non_empty_env(*env_names)
        if value is not None:
            provider_options[option_name] = value
    return provider_options
