// 这个文件负责保存 chatbox 会话里的纯消息工具函数。
// 它主要处理消息 id、时间、thread_id、会话标题和会话摘要更新，不直接依赖 React 状态。

import type { ChatMessage } from "@/lib/session-machine";

import type { Conversation } from "@/lib/chatbox/types";

// 使用场景：创建用户消息或助手消息时调用。
// 实现效果：返回当前时间的小时和分钟，用于显示在聊天气泡底部。
// 为什么这样写：聊天消息的时间目前只用于前端展示，不依赖后端时区换算，放在这里最简单直接。
export function currentTime() {
  return new Intl.DateTimeFormat("en", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date());
}

// 使用场景：前端临时创建一条消息时调用。
// 实现效果：生成一个带角色前缀的唯一 id，作为 React 渲染消息列表时的 key。
// 为什么这样写：当前后端 /chat 只返回消息文本，没有单独的 message id，所以先由前端生成临时 id。
export function createMessageId(role: ChatMessage["role"]) {
  return `${role}-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

// 使用场景：用户点击新建会话，或者首次发送消息自动创建会话时调用。
// 实现效果：优先在前端生成 UUID，后续发送消息时作为 thread_id 传给后端，并展示在 `/c/{id}` 地址中。
// 为什么这样写：
// 1. 后端现在没有单独的“创建会话”接口，所以前端仍然先生成 id。
// 2. UUID 比旧版 `thread-时间戳-随机数` 更适合放在地址栏里，视觉上更接近 ChatGPT 的会话链接。
// 3. 极旧浏览器如果没有 crypto.randomUUID，就退回旧方案，避免因为 id 生成失败导致无法发起第一轮聊天。
export function createSessionId() {
  if (
    typeof crypto !== "undefined" &&
    typeof crypto.randomUUID === "function"
  ) {
    return crypto.randomUUID();
  }

  return `thread-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

// 使用场景：用用户第一条消息生成侧边栏会话标题时调用。
// 实现效果：把过长标题截断到 20 个字符，避免侧边栏文字太长影响布局。
export function truncateTitle(text: string) {
  return text.length > 20 ? `${text.slice(0, 20)}...` : text;
}

// 使用场景：用户提交输入框内容后调用。
// 实现效果：把普通文本包装成 user 角色的 ChatMessage，供消息列表立即渲染。
// 为什么这样写：用户消息会先乐观显示，等后端返回后再补充助手回复，界面会更顺滑。
export function createUserMessage(content: string): ChatMessage {
  return {
    id: createMessageId("user"),
    role: "user",
    content,
    time: currentTime(),
  };
}

// 使用场景：后端返回回复，或者请求失败需要在聊天区显示错误时调用。
// 实现效果：把文本包装成 assistant 角色的 ChatMessage，追加到当前会话。
// 为什么这样写：把错误也当成 assistant 消息渲染，用户不需要额外看 toast 或控制台就能知道发生了什么。
export function createAssistantMessage(content: string): ChatMessage {
  return {
    id: createMessageId("assistant"),
    role: "assistant",
    content,
    time: currentTime(),
  };
}

// 使用场景：active 会话的消息发生变化后，需要同步侧边栏摘要时调用。
// 实现效果：新增或更新会话列表中的一项，标题来自第一条用户消息，预览来自最后一条消息。
// 为什么这样写：侧边栏只需要摘要信息，不需要保存整段聊天记录，把这部分逻辑抽出来后页面会更清楚。
export function upsertConversation(
  conversations: Conversation[],
  id: string,
  messages: ChatMessage[],
) {
  const firstUserMessage = messages.find((message) => message.role === "user");
  const lastMessage = messages.at(-1);
  const nextConversation: Conversation = {
    id,
    title: firstUserMessage ? truncateTitle(firstUserMessage.content) : "新会话",
    preview: lastMessage?.content ?? "开始新的对话",
    time: "Now",
  };
  const existing = conversations.find((conversation) => conversation.id === id);

  if (!existing) {
    return [nextConversation, ...conversations];
  }

  if (
    existing.title === nextConversation.title &&
    existing.preview === nextConversation.preview &&
    existing.time === nextConversation.time
  ) {
    return conversations;
  }

  return conversations.map((conversation) =>
    conversation.id === id ? nextConversation : conversation,
  );
}
