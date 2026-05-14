import { ChatPageShell } from "@/components/chatbox/chat-page-shell";

// 使用场景：用户刷新或直接打开 `/c/{sessionId}` 这种会话链接时由 Next.js 渲染。
// 实现效果：先渲染同一套聊天页面，再由客户端 Hook 从地址栏读取 sessionId 并恢复历史消息。
// 为什么这样写：如果只用 history.pushState 改地址，刷新 `/c/...` 会找不到页面；
// 增加这个动态路由后，分享链接和浏览器刷新都能稳定进入同一个聊天界面。
export default function ChatSessionPage() {
  return <ChatPageShell />;
}
