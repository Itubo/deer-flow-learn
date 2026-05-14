import { ChatPageShell } from "@/components/chatbox/chat-page-shell";

// 使用场景：用户访问根路径 `/` 时由 Next.js 渲染。
// 实现效果：展示空白草稿态聊天页；真正的聊天交互由 ChatPageShell 这个客户端组件负责。
export default function ChatPage() {
  return <ChatPageShell />;
}
