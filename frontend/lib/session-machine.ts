// 这个文件是 chatbox 的会话状态工具层。
// 它负责定义会话状态类型、消息类型，以及几个最基础的状态切换函数。
// 页面和 Hook 会依赖这里的联合类型来约束“不同状态下能读取哪些字段”。

// 一条聊天消息在前端页面里的结构。
// 后端目前只返回 assistant 的文本，前端会补充 id、角色和显示时间。
export type ChatMessage = {
  id: string;
  role: "assistant" | "user";
  content: string;
  time: string;
  // 使用场景：前端需要临时表达一条消息还没有拿到最终正文时使用。
  // 实现效果：例如用户刚提交问题、流式正文还没到达时，assistant 消息会带上 pending，
  // 页面就可以把它渲染成“正在请求后台”的占位气泡；历史消息通常没有这个字段。
  status?: "pending";
};

// Chatbox 的核心生命周期状态。
// 用联合类型可以让 TypeScript 帮我们约束：不同状态只能读取自己拥有的字段。
export type SessionState =
  // idle：首次进入页面，或者恢复失败后回到空状态，还没有任何会话 id。
  | { status: "idle" }
  // loading：页面发现了 session id，正在尝试恢复历史消息。
  | { status: "loading"; id: string }
  // active：会话已经可用，页面可以展示和追加消息。
  | { status: "active"; id: string; messages: ChatMessage[] }
  // error：恢复会话失败时展示错误原因，用户可以返回或新建会话。
  | { status: "error"; reason: string };

// 使用场景：React/Next.js 第一次渲染页面时调用，尤其是服务端 HTML 和浏览器 hydration 阶段。
// 实现效果：固定返回 idle，保证服务端和客户端第一次渲染一致，避免 hydration mismatch。
export function getHydrationSafeInitialSession(): SessionState {
  // Next.js 会先在服务端生成 HTML，再由浏览器接管。
  // 为了避免 hydration mismatch，首次渲染必须和服务端保持一致：永远先是 idle。
  // 浏览器里的 URL/localStorage 恢复逻辑放到 useEffect 中，在 hydration 之后再执行。
  return { status: "idle" };
}

// 使用场景：从 URL 路径、旧版查询参数或兼容旧调用方的保留参数中读取 session id 后调用。
// 实现效果：去掉前后空格，并把空字符串统一转换成 null，方便后续判断是否有有效会话。
function normalizeSessionId(id: string | null | undefined) {
  // 统一清理空字符串，避免把 "/c/   " 或 "?session=   " 当作有效会话 id。
  const trimmed = id?.trim();
  return trimmed ? trimmed : null;
}

// 使用场景：页面需要从 `/c/{sessionId}` 这种 ChatGPT 风格路径中读取会话 id 时调用。
// 实现效果：如果路径符合 `/c/{id}` 或 `/c/{id}/`，就返回解码后的 id；其他路径返回 null。
// 为什么这样写：会话 id 可能包含旧版 `thread-...` 或新版 UUID，统一从路径中解析后，后续恢复逻辑不需要关心 URL 形状。
function getSessionIdFromPath(pathname: string) {
  const match = pathname.match(/^\/c\/([^/]+)\/?$/);
  const encodedSessionId = match?.[1];
  if (!encodedSessionId) {
    return null;
  }

  try {
    return normalizeSessionId(decodeURIComponent(encodedSessionId));
  } catch {
    // 如果用户手动输入了非法百分号编码，直接视为没有有效会话 id，避免页面初始化时报错。
    return null;
  }
}

// 使用场景：页面 hydration 完成后，需要判断是否要根据地址栏恢复已有会话时调用。
// 实现效果：优先读取新版 `/c/{sessionId}` 路径，其次兼容旧版 `?session=` 参数；都没有时返回 null。
export function getInitialSessionId(
  pathname: string,
  search: string,
  storedSessionId: string | null,
) {
  // 新版 URL 使用 `/c/{sessionId}`，这比 `?session=` 更接近 ChatGPT 的地址栏形态。
  const sessionFromPath = getSessionIdFromPath(pathname);
  if (sessionFromPath) {
    return sessionFromPath;
  }

  // 旧版 `?session=` 继续保留读取能力。
  // 这样用户收藏过的旧链接不会直接失效，恢复成功后 Hook 会把地址替换成新版 `/c/{id}`。
  const sessionFromQuery = normalizeSessionId(
    new URLSearchParams(search).get("session"),
  );
  if (sessionFromQuery) {
    return sessionFromQuery;
  }

  // storedSessionId 参数暂时保留，是为了兼容调用方和测试结构。
  // 现在会话恢复完全由 URL 和后端 transcript 接口负责，所以这里明确忽略浏览器本地存储来源。
  void storedSessionId;
  return null;
}

// 使用场景：发现可恢复的 session id，准备加载历史消息时调用。
// 实现效果：把状态切换成 loading，并记录当前要恢复的会话 id。
export function startRestoreSession(id: string): SessionState {
  // 进入 loading 状态后，页面层会异步加载历史消息。
  return { status: "loading", id };
}

// 使用场景：用户新建会话，或者 idle/error 状态下发送第一条消息时调用。
// 实现效果：创建一个 active 会话状态，并初始化为空消息列表。
export function startActiveSession(id: string): SessionState {
  // 新建会话时先给空消息列表，用户发送第一条消息后再追加。
  return { status: "active", id, messages: [] };
}

// 使用场景：用户点击“新建对话”按钮，但还没有发送第一条消息时调用。
// 实现效果：返回 idle 状态，让右侧显示居中的欢迎输入框，并且不提前创建空 session。
export function startDraftSession(): SessionState {
  return { status: "idle" };
}

// 使用场景：恢复历史消息成功后调用。
// 实现效果：把 loading 状态切换成 active，并把恢复到的历史消息放进会话状态。
export function restoreSessionSuccess(
  id: string,
  messages: ChatMessage[],
): SessionState {
  // 恢复成功后，loading 状态会变成 active，并带上历史消息。
  return { status: "active", id, messages };
}

// 使用场景：恢复历史消息失败、session 过期或本地数据损坏时调用。
// 实现效果：把状态切换成 error，并保存失败原因供 UI 展示。
export function failRestoreSession(reason: string): SessionState {
  // 恢复失败不直接崩溃页面，而是进入 error 状态让 UI 给用户选择。
  return { status: "error", reason };
}

// 使用场景：用户消息或后端回复需要追加到当前会话时调用。
// 实现效果：如果当前是 active，就返回追加消息后的新状态；如果不是 active，就保持原状态不变。
export function appendSessionMessage(
  session: SessionState,
  message: ChatMessage,
): SessionState {
  // 只有 active 状态才允许追加消息。
  // idle/loading/error 下没有 messages 字段，直接返回原状态最安全。
  if (session.status !== "active") {
    return session;
  }

  // 使用新数组而不是原地 push，符合 React 的不可变状态更新习惯。
  return {
    ...session,
    messages: [...session.messages, message],
  };
}

// 使用场景：用户点击侧边栏中的某个会话时调用。
// 实现效果：如果点击的是当前 active 或 loading 的会话，返回 false，避免重复恢复和重复渲染；点击其他会话才返回 true。
export function shouldRestoreSelectedSession(
  session: SessionState,
  selectedSessionId: string,
) {
  if (
    (session.status === "active" || session.status === "loading") &&
    session.id === selectedSessionId
  ) {
    return false;
  }

  return true;
}
