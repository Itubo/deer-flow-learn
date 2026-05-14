// 这个文件负责处理 chatbox 会话的“浏览器 URL 状态”和“后端会话查询”。
// 它不再读写 localStorage，而是把地址栏 `/c/{sessionId}` 路径和后端 transcript 接口集中到一起，
// 这样 Hook 里就不用同时处理浏览器细节和 HTTP 调用细节。

import {
  fetchChatSessionMessages,
  fetchChatSessions,
} from "@/lib/chat-api";

// 使用场景：需要把内部会话 id 展示到浏览器地址栏时调用。
// 实现效果：把普通字符串 id 编码成 `/c/{id}` 路径，避免特殊字符破坏 URL 结构。
// 为什么这样写：后端仍然使用 thread_id 字段保存会话，但前端地址栏展示成类似 ChatGPT 的短路径更直观。
function buildSessionPath(id: string) {
  return `/c/${encodeURIComponent(id)}`;
}

// 使用场景：新建会话、恢复会话或同步浏览器地址栏时调用。
// 实现效果：把 session id 写入 `/c/{sessionId}` 路径，让刷新和分享链接都能定位到同一会话。
export function updateSessionUrl(id: string, mode: "push" | "replace" = "push") {
  window.history[mode === "push" ? "pushState" : "replaceState"](
    { session: id },
    "",
    buildSessionPath(id),
  );
}

// 使用场景：恢复失败或用户回到 idle 状态时调用。
// 实现效果：回到根路径 `/`，避免地址栏继续指向一个不可用会话。
export function clearSessionUrl() {
  window.history.replaceState({}, "", "/");
}

// 使用场景：状态进入 loading 后，需要加载指定会话历史消息时调用。
// 实现效果：请求后端 transcript 接口，返回该会话完整消息数组。
export async function fetchSessionMessages(id: string) {
  return fetchChatSessionMessages(id);
}

// 使用场景：页面初始化侧边栏，或一轮聊天结束后需要刷新摘要列表时调用。
// 实现效果：请求后端会话列表接口，并返回所有会话摘要。
export async function fetchSessionConversations() {
  return fetchChatSessions();
}
