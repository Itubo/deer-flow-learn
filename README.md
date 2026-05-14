# Deer Flow Demo

这是一个本地学习用的 Agent 聊天项目，包含 FastAPI 后端和 Next.js 前端。

项目目标是把一个简化版的聊天应用拆成清晰的前后端结构，方便学习：

- 前端如何维护聊天会话、调用后端接口、消费流式 SSE 响应。
- 后端如何用 FastAPI 暴露聊天接口、健康检查接口和会话恢复接口。
- Agent 层如何在 LangGraph、DeepAgents 和本地 fallback 回复之间切换。

## 项目结构

```text
F:\learn-llm\agent\deer-flow-demo
├── backend/                  # FastAPI 后端
│   ├── app/
│   │   ├── main.py           # 后端接口入口
│   │   ├── schemas.py        # 请求和响应模型
│   │   └── chatbox/          # Agent、配置、流式响应、历史记录等核心逻辑
│   ├── .env.example          # 后端环境变量模板
│   ├── requirements.txt      # 后端 Python 依赖
│   └── run.py                # 本地启动后端的入口
├── frontend/                 # Next.js 前端
│   ├── app/                  # Next.js App Router 页面
│   ├── components/           # UI 组件和聊天组件
│   ├── lib/                  # 前端 API、会话状态机和工具函数
│   ├── .env.example          # 前端环境变量模板
│   └── package.json          # 前端依赖和脚本
├── .gitignore                # Git 忽略规则
├── AGENTS.md                 # 给后续 Agent 的协作说明
└── pyproject.toml            # Python 项目基础信息
```

## 环境要求

建议在 Windows PowerShell 中操作。

需要提前安装：

- Python 3.12 或更高版本。
- Node.js 和 npm。
- Git。

## 第一次启动

### 1. 配置后端环境变量

复制后端环境变量模板：

```powershell
Copy-Item -LiteralPath backend\.env.example -Destination backend\.env
```

然后编辑 `backend\.env`，至少关注这些配置：

```text
DEER_FLOW_AGENT_MODE=langgraph
DEER_FLOW_LLM_PROVIDER=openai
DEER_FLOW_LLM_MODEL=
DEER_FLOW_OPENAI_API_KEY=
```

如果暂时不填写模型名和 API Key，后端会走项目里的本地 fallback 逻辑，适合先验证前后端是否能跑通。

### 2. 安装并启动后端

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

后端默认启动在：

```text
http://127.0.0.1:8000
```

可以打开这个地址验证健康检查：

```text
http://127.0.0.1:8000/health
```

### 3. 配置前端环境变量

重新打开一个 PowerShell 窗口，回到项目根目录后执行：

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo
Copy-Item -LiteralPath frontend\.env.example -Destination frontend\.env.local
```

`frontend\.env.local` 默认内容是：

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

这个地址要和后端实际启动地址保持一致。

### 4. 安装并启动前端

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo\frontend
npm.cmd install
npm.cmd run dev
```

前端默认启动在：

```text
http://localhost:3000
```

如果 `3000` 端口被占用，Next.js 可能会自动切换到 `3001`。

## 常用命令

### 后端

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo\backend
.\.venv\Scripts\Activate.ps1
python run.py
```

运行后端测试：

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo\backend
pytest
```

### 前端

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo\frontend
npm.cmd run dev
```

构建前端：

```powershell
Set-Location F:\learn-llm\agent\deer-flow-demo\frontend
npm.cmd run build
```

## 主要接口

后端接口入口在 `backend\app\main.py`。

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| `GET` | `/health` | 检查后端是否启动，并返回当前 Agent 配置摘要。 |
| `POST` | `/chat` | 普通聊天接口，一次请求返回完整助手回复。 |
| `POST` | `/chat/stream` | 流式聊天接口，通过 SSE 逐步返回助手回复。 |
| `GET` | `/chat/sessions` | 返回当前内存中的会话摘要列表。 |
| `GET` | `/chat/sessions/{thread_id}` | 返回指定会话的完整聊天记录。 |

## 环境变量说明

### 后端 `backend\.env`

常用配置：

- `DEER_FLOW_AGENT_MODE`：选择 Agent 模式，可选 `langgraph` 或 `deepagents`。
- `DEER_FLOW_LLM_PROVIDER`：选择模型供应商，例如 `openai` 或 `anthropic`。
- `DEER_FLOW_LLM_MODEL`：模型名称，例如 OpenAI 兼容模型名。
- `DEER_FLOW_LLM_TEMPERATURE`：模型温度，学习阶段建议从 `0` 开始。
- `DEER_FLOW_ENABLE_WEB_SEARCH`：是否启用 Tavily 联网搜索工具。
- `TAVILY_API_KEY`：Tavily 搜索 API Key。
- `DEER_FLOW_OPENAI_API_KEY`：OpenAI 或 OpenAI 兼容服务的 API Key。
- `DEER_FLOW_OPENAI_BASE_URL`：OpenAI 兼容网关地址，使用官方 OpenAI 时通常不用填。
- `DEER_FLOW_ANTHROPIC_API_KEY`：Anthropic API Key。
- `DEER_FLOW_ANTHROPIC_BASE_URL`：Anthropic 兼容网关地址。

### 前端 `frontend\.env.local`

常用配置：

- `NEXT_PUBLIC_API_BASE_URL`：前端请求后端时使用的基础地址。

## Git 注意事项

如果 Git 提示 `detected dubious ownership`，说明当前 Windows 用户和仓库目录的所有者不一致。确认这是你自己的本地项目后，可以执行：

```powershell
git config --global --add safe.directory "F:/learn-llm/agent/deer-flow-demo"
```

然后再执行常规 Git 命令：

```powershell
git add .
git commit -m "初始化项目文档"
```

## 学习建议

建议按这个顺序阅读代码：

1. `frontend\app\page.tsx`：了解首页如何挂载聊天页面。
2. `frontend\components\chatbox`：了解聊天界面如何拆组件。
3. `frontend\lib\chat-api.ts`：了解前端如何调用后端接口和解析 SSE。
4. `frontend\lib\session-machine.ts`：了解前端会话状态如何集中管理。
5. `backend\app\main.py`：了解 FastAPI 路由如何组织。
6. `backend\app\schemas.py`：了解请求和响应模型如何定义。
7. `backend\app\chatbox`：了解 Agent、模型配置、工具和历史记录如何拆分。
