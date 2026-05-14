# AGENTS.md

## 项目基本信息

这是一个本地学习项目，当前运行环境是 Windows。

仓库根目录：

```text
F:\learn-llm\agent\deer-flow-demo
```

主要目录：

```text
backend/   FastAPI 后端代码
frontend/  Next.js 前端代码
```

## 对后续 Agent 的要求

1. 回复和解释尽量使用中文。
2. 代码注释需要使用中文，并且尽量详细。
3. 我是初学者，修改代码时请多解释“为什么这样写”，不要只给结论。
4. 如果涉及复杂逻辑，请优先拆成小函数，并在关键位置写清楚中文注释。
5. 不要一次性做大范围重构，除非我明确要求。
6. 修改前请先阅读相关文件，理解现有写法，再按项目当前风格改。
7. 如果命令、路径或环境只适用于 Windows，请直接使用 Windows 写法。
8. 修改文件后，需要在最终回复中说明“修改了哪些文件”和“每个文件为什么要改”。
9. 如果某个文件的修改对初学者不直观，请补充说明这个文件在项目中的作用。
10. 对主要逻辑函数必须添加中文注释，说明“函数使用场景”和“函数实现了什么效果”。

## Windows 环境注意事项

本项目默认在 Windows PowerShell 下操作。

常用路径示例：

```powershell
F:\learn-llm\agent\deer-flow-demo
```

运行命令时优先使用 PowerShell 语法，例如：

```powershell
Get-ChildItem
Set-Location frontend
npm.cmd run build
```

如果使用 npm，建议在 Windows 下写成：

```powershell
npm.cmd install
npm.cmd run dev
npm.cmd run build
```

不要默认使用 Linux/macOS 专用命令，例如：

```bash
rm -rf
chmod +x
export VAR=value
```

如果确实需要删除文件，请优先使用 PowerShell 的安全写法，并确认目标路径：

```powershell
Remove-Item -LiteralPath "目标路径" -Recurse -Force
```

## 注释风格

代码中的注释请使用中文。

注释应解释“目的”和“原因”，而不是简单重复代码本身。

主要逻辑函数上方需要写函数级注释。函数级注释至少说明两点：

1. 使用场景：这个函数什么时候会被调用。
2. 实现效果：这个函数调用后会改变什么，或者返回什么结果。

如果是抽象出来的工具层函数（例如 `utils`、`tools`、`infrastructure`、公共 helper、适配器函数），除了上面两点，还要尽量补充下面这些信息：

1. 这个函数通常由谁调用，位于哪一层。
2. 参数应该怎么传，调用时传入什么类型的数据。
3. 如果参数是对象、字典、配置项或状态对象，要写清楚里面包含哪些关键属性。
4. 如果函数内部会把参数重新整理成另一种结构，也要写清楚最终会整理成什么格式。
5. 返回值是什么结构，上层通常会怎么使用这个返回值。

也就是说，越是“被抽象出去、调用方看不到内部细节”的函数，注释越要具体，不能只写一句“构建工具”或“调用接口”。

推荐：

```ts
// 使用场景：页面加载后发现 URL 中有 session 参数时调用。
// 实现效果：进入 loading 状态并尝试恢复历史消息，恢复成功后切换到 active。
function restoreSession(id: string) {
  setSession({ status: "loading", id });
}
```

不推荐：

```ts
// 恢复 session
function restoreSession(id: string) {
  setSession({ status: "loading", id });
}
```

推荐：

```ts
// idle 表示用户刚进入页面，还没有创建任何会话。
// 这里不提前创建 session，是为了避免产生大量空会话。
const [session, setSession] = useState<SessionState>({ status: "idle" });
```

不推荐：

```ts
// 设置 session
setSession(nextSession);
```

对于初学者不容易理解的内容，请尽量补充上下文，例如：

```ts
// pushState 只修改浏览器地址栏，不会刷新页面。
// 这样用户刷新页面时，可以通过 URL 里的 session 参数恢复会话。
window.history.pushState({}, "", `?session=${sessionId}`);
```

如果是工具层函数，推荐写成这种更详细的风格：

```py
def invoke_runnable_app(app: Any, message: str, thread_id: str) -> dict[str, Any]:
    """调用 LangGraph 或 DeepAgents runnable。

    使用场景：agent 层需要把当前用户输入送进 runnable 时调用。
    实现效果：统一把 message 和 thread_id 整理成 runnable 可识别的输入和配置结构。

    传参方式：
    - app：传入一个支持 invoke(input, config) 的 runnable 对象。
    - message：传入当前用户输入的纯文本字符串。
    - thread_id：传入当前会话 id，用来命中同一段记忆。


    返回结果：
    - 返回 runnable 执行后的字典结果。
    - 上层通常会继续从结果里的 messages 字段提取最后一条 assistant 消息。
    """
```

## 修改文件说明

每次修改完成后，请在最终回复里补充文件级说明。

说明格式可以参考：

```text
修改文件：

1. frontend/app/page.tsx
   - 这个文件是前端首页和聊天界面的主入口。
   - 本次修改把会话状态集中到一个状态机里，避免多个 state 互相冲突。

2. frontend/lib/session-machine.ts
   - 这个文件保存会话状态类型和状态切换函数。
   - 把状态逻辑拆出来后，页面组件只负责渲染，初学者更容易理解。
```

如果修改的是代码文件，也要在代码内部为关键逻辑加中文注释。

文件级说明和代码注释的区别：

```text
文件级说明：写在最终回复里，告诉我“哪个文件为什么改”。
代码注释：写在代码文件里，解释“这段代码为什么这样写”。
```

## 前端开发说明

前端目录是：

```text
frontend/
```

常用命令：

```powershell
Set-Location frontend
npm.cmd run dev
npm.cmd run build
```

前端使用 Next.js、React、TypeScript。

开发时请注意：

1. 状态逻辑尽量集中到自定义 Hook 或独立工具函数中。
2. UI 组件只负责根据状态渲染，不要混入太多业务判断。
3. TypeScript 类型要写清楚，避免使用 `any`。
4. 如果新增复杂状态，请优先定义明确的联合类型。
5. 代码里已有中文文案时，请保持中文风格一致。

## 后端开发说明

后端目录是：

```text
backend/
```

后端使用 FastAPI。

开发时请注意：

1. 请求和响应模型优先写在 `backend/app/schemas.py`。
2. 接口逻辑优先写在 `backend/app/main.py`。
3. 如果新增字段，请同步更新 Pydantic schema。
4. 对初学者不易理解的 FastAPI 装饰器、请求体验证、CORS 配置等，请写中文注释。

## 验证要求

修改代码后，尽量运行相关验证命令。

前端常用验证：

```powershell
Set-Location frontend
npm.cmd run build
```

后端常用验证：

```powershell
Set-Location backend
pytest
```

如果因为本地环境、依赖、端口占用或权限问题无法运行，请在最终说明里明确写出：

1. 尝试运行了什么命令。
2. 失败的错误信息是什么。
3. 代码本身是否已经完成修改。

## 给初学者的解释要求

在最终回复中，请尽量包含：

1. 改了哪些文件。
2. 每个文件为什么要改。
3. 关键逻辑如何工作。
4. 如何运行或验证。
5. 如果有风险或未完成项，请直接说明。

请避免只说“已完成”。我更需要知道代码为什么这样组织，以及后续如何继续学习和维护。
