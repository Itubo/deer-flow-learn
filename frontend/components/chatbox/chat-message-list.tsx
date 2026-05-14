import { Bot, LoaderCircle, User } from "lucide-react";

import { AssistantMarkdownMessage } from "@/components/chatbox/assistant-markdown-message";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { ChatMessage } from "@/lib/session-machine";
import { cn } from "@/lib/utils";

// 这个组件负责渲染聊天消息列表。
// 它只关心“有哪些消息、每条消息怎么显示”，不负责恢复会话或发送消息。

type ChatMessageListProps = {
  messages: ChatMessage[];
};

// 使用场景：渲染每条消息前判断它是不是“助手回复还没真正返回”的临时气泡。
// 实现效果：只把 assistant 且 status=pending 的消息当成等待态，避免用户消息或历史消息被误渲染成加载中。
function isPendingAssistantMessage(message: ChatMessage) {
  return message.role === "assistant" && message.status === "pending";
}

// 使用场景：聊天气泡需要根据角色和消息状态显示不同内容时调用。
// 实现效果：
// 1. pending 助手消息显示旋转图标和“正在请求后台”。
// 2. 助手普通消息按 Markdown 渲染。
// 3. 用户消息继续按纯文本渲染，避免用户输入符号被误解析成排版。
function renderMessageContent(message: ChatMessage) {
  if (isPendingAssistantMessage(message)) {
    return (
      <span
        className="inline-flex items-center gap-2 text-muted-foreground"
        role="status"
        aria-live="polite"
      >
        <LoaderCircle className="size-4 animate-spin" aria-hidden="true" />
        正在努力加载...
      </span>
    );
  }

  if (message.role === "assistant") {
    return <AssistantMarkdownMessage content={message.content} />;
  }

  return <p className="whitespace-pre-wrap break-words">{message.content}</p>;
}

// 使用场景：session.status 为 active，需要展示当前会话消息时调用。
// 实现效果：把消息数组渲染成左右区分的聊天气泡列表，空会话时显示空状态。
export function ChatMessageList({ messages }: ChatMessageListProps) {
  return (
    <ScrollArea className="min-h-0 flex-1">
      <div className="mx-auto flex w-full max-w-4xl flex-col gap-5 px-4 py-6">
        {messages.length === 0 ? (
          <div className="flex min-h-[45vh] items-center justify-center text-sm text-muted-foreground">
            开始新的对话
          </div>
        ) : (
          messages.map((message) => {
            const isUser = message.role === "user";
            return (
              <div
                key={message.id}
                className={cn("flex gap-3", isUser && "justify-end")}
              >
                {!isUser && (
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary text-primary-foreground">
                    <Bot className="size-4" />
                  </span>
                )}
                <div
                  className={cn(
                    "flex max-w-[78%] flex-col gap-1",
                    isUser ? "items-end" : "items-start",
                  )}
                >
                  <div
                    className={cn(
                      "rounded-2xl px-3 py-2 text-sm leading-6 shadow-sm",
                      isUser
                        ? "bg-primary text-primary-foreground"
                        : "border bg-card",
                    )}
                  >
                    {renderMessageContent(message)}
                  </div>
                  <p className="px-1 text-[11px] text-muted-foreground">
                    {message.time}
                  </p>
                </div>
                {isUser && (
                  <span className="flex size-9 shrink-0 items-center justify-center rounded-md border bg-card">
                    <User className="size-4" />
                  </span>
                )}
              </div>
            );
          })
        )}
      </div>
    </ScrollArea>
  );
}
