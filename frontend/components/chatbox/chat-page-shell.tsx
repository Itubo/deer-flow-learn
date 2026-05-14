"use client";

import { useMemo, useState } from "react";
import { Plus, Search } from "lucide-react";

import { ChatHeader } from "@/components/chatbox/chat-header";
import { ConversationList } from "@/components/chatbox/conversation-list";
import { ChatSessionView } from "@/components/chatbox/chat-session-view";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useChatSession } from "@/lib/chatbox/use-chat-session";
import { shouldRestoreSelectedSession } from "@/lib/session-machine";
import { useBackendConnection } from "@/lib/use-backend-connection";
import { cn } from "@/lib/utils";

// 使用场景：根路径 `/` 和会话路径 `/c/[sessionId]` 都需要渲染完整聊天界面时调用。
// 实现效果：集中组织页面级状态、连接自定义 Hook，并把数据交给更小的组件去渲染。
// 为什么这样写：Next.js 的不同路由只负责“入口地址”，真正的聊天界面复用同一个客户端组件，
// 这样后续修改侧边栏、输入框或消息区时，不需要在多个 page.tsx 中重复维护同一份 JSX。
export function ChatPageShell() {
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [draft, setDraft] = useState("");
  const backendConnection = useBackendConnection();
  const {
    session,
    conversations,
    isSending,
    restoreSession,
    resetToIdle,
    sendMessage,
  } = useChatSession();

  // active 和 loading 都对应一个明确的会话 id，可以用来高亮侧边栏当前项。
  // idle 和 error 没有可继续聊天的会话，所以不高亮任何列表项。
  const activeSessionId =
    session.status === "active" || session.status === "loading"
      ? session.id
      : null;

  const activeTitle = useMemo(() => {
    if (session.status === "idle") {
      return "Chat";
    }

    if (session.status === "loading") {
      return "Restoring session";
    }

    if (session.status === "error") {
      return "Session unavailable";
    }

    return (
      conversations.find((conversation) => conversation.id === session.id)
        ?.title ?? "Chat"
    );
  }, [conversations, session]);

  // 使用场景：用户点击侧边栏顶部的新建按钮时调用。
  // 实现效果：回到 idle 草稿态，让输入框回到欢迎页中间位置，并清空当前草稿。
  function handleNewConversation() {
    resetToIdle();
    setDraft("");
  }

  // 使用场景：用户点击侧边栏中的某个历史会话时调用。
  // 实现效果：进入该会话的恢复流程，并清空当前输入框草稿。
  function handleSelectConversation(conversationId: string) {
    if (!shouldRestoreSelectedSession(session, conversationId)) {
      return;
    }

    restoreSession(conversationId);
    setDraft("");
  }

  // 使用场景：欢迎区输入框和页脚输入框提交消息时调用。
  // 实现效果：把当前草稿交给会话 Hook 处理，并先清空输入框，让界面立即回到可继续输入的状态。
  async function handleSubmitMessage() {
    const message = draft.trim();
    if (!message) {
      return;
    }

    setDraft("");
    await sendMessage(message);
  }

  return (
    <main className="flex h-dvh overflow-hidden bg-background">
      <aside
        className={cn(
          "hidden h-full shrink-0 border-r bg-card transition-[width] duration-300 md:block",
          sidebarOpen ? "w-80" : "w-0 border-r-0",
        )}
        aria-hidden={!sidebarOpen}
      >
        <div
          className={cn(
            "flex h-full min-w-80 flex-col",
            !sidebarOpen && "pointer-events-none opacity-0",
          )}
        >
          <div className="flex h-16 items-center justify-between border-b px-4">
            <div>
              <h1 className="text-base font-semibold">Chatbox</h1>
              <p className="text-xs text-muted-foreground">
                {conversations.length} threads
              </p>
            </div>
            <Button
              size="icon"
              variant="ghost"
              aria-label="New chat"
              onClick={handleNewConversation}
            >
              <Plus />
            </Button>
          </div>

          <div className="p-4">
            <div className="flex h-10 items-center gap-2 rounded-md border bg-background px-3 text-sm text-muted-foreground">
              <Search className="size-4" />
              <span>Search threads</span>
            </div>
          </div>

          <ScrollArea className="min-h-0 flex-1 px-3 pb-4">
            <ConversationList
              conversations={conversations}
              activeSessionId={activeSessionId}
              onSelectConversation={handleSelectConversation}
            />
          </ScrollArea>
        </div>
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        <ChatHeader
          activeTitle={activeTitle}
          sidebarOpen={sidebarOpen}
          backendConnection={backendConnection}
          onToggleSidebar={() => setSidebarOpen((open) => !open)}
        />

        {sidebarOpen && (
          <div className="border-b bg-card md:hidden">
            <ScrollArea className="max-h-72 p-3">
              <ConversationList
                conversations={conversations}
                activeSessionId={activeSessionId}
                onSelectConversation={(conversationId) => {
                  handleSelectConversation(conversationId);
                  setSidebarOpen(false);
                }}
                itemClassName="text-sm"
                titleClassName="block"
              />
            </ScrollArea>
          </div>
        )}

        <ChatSessionView
          session={session}
          draft={draft}
          onDraftChange={setDraft}
          onSubmitMessage={handleSubmitMessage}
          isSending={isSending}
          backendConnection={backendConnection}
          onResetToIdle={resetToIdle}
          onNewConversation={handleNewConversation}
        />
      </section>
    </main>
  );
}
