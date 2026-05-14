import { cn } from "@/lib/utils";

import type { Conversation } from "@/lib/chatbox/types";

// 这个组件负责渲染侧边栏里的会话按钮列表。
// 页面桌面端和移动端都复用它，这样会话高亮和点击逻辑只维护一份。

type ConversationListProps = {
  conversations: Conversation[];
  activeSessionId: string | null;
  onSelectConversation: (conversationId: string) => void;
  className?: string;
  itemClassName?: string;
  titleClassName?: string;
};

// 使用场景：桌面侧边栏和移动端会话抽屉都需要显示会话列表时调用。
// 实现效果：把会话数组渲染成一组按钮，并自动高亮当前 activeSessionId 对应的项。
export function ConversationList({
  conversations,
  activeSessionId,
  onSelectConversation,
  className,
  itemClassName,
  titleClassName,
}: ConversationListProps) {
  return (
    <div className={cn("space-y-1", className)}>
      {conversations.map((conversation) => (
        <button
          key={conversation.id}
          type="button"
          onClick={() => onSelectConversation(conversation.id)}
          className={cn(
            "flex min-h-9 w-full items-center rounded-md px-3 py-1.5 text-left transition-colors hover:bg-accent",
            activeSessionId === conversation.id && "bg-accent",
            itemClassName,
          )}
        >
          <span className={cn("truncate text-sm font-medium", titleClassName)}>
            {conversation.title}
          </span>
        </button>
      ))}
    </div>
  );
}
