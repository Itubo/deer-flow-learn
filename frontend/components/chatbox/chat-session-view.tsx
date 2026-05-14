import { Button } from "@/components/ui/button";
import {
  BACKEND_START_COMMAND,
  getBackendHintTone,
} from "@/lib/chatbox/backend-ui";
import type { BackendConnectionStatus } from "@/lib/use-backend-connection";
import type { SessionState } from "@/lib/session-machine";
import { cn } from "@/lib/utils";

import { ChatComposer } from "@/components/chatbox/chat-composer";
import { ChatMessageList } from "@/components/chatbox/chat-message-list";
import { ChatRestoringOverlay } from "@/components/chatbox/chat-restoring-overlay";

// 这个组件负责按 session.status 分发聊天主区域视图。
// 它把 idle、loading、active、error 四种界面集中在一个地方，方便初学者从状态机角度理解页面。

type ChatSessionViewProps = {
  session: SessionState;
  draft: string;
  onDraftChange: (value: string) => void;
  onSubmitMessage: () => void | Promise<void>;
  isSending: boolean;
  backendConnection: BackendConnectionStatus;
  onResetToIdle: () => void;
  onNewConversation: () => void;
};

// 使用场景：首页欢迎区在后端未连接或正在检查时调用。
// 实现效果：渲染一个面向联调场景的提示卡片，告诉用户当前状态、详细原因，以及启动后端的 PowerShell 命令。
function renderBackendHint(status: BackendConnectionStatus) {
  if (status.state === "available") {
    return null;
  }

  return (
    <div
      className={cn(
        "mb-4 rounded-2xl border px-4 py-3 text-sm shadow-sm",
        getBackendHintTone(status.state),
      )}
    >
      <p className="font-medium">{status.summary}</p>
      <p className="mt-1 leading-6">{status.detail}</p>
      <p className="mt-2 font-mono text-xs text-current/80">
        {BACKEND_START_COMMAND}
      </p>
    </div>
  );
}

// 使用场景：ChatPage 每次渲染主聊天区域时调用。
// 实现效果：只根据 session.status 映射 UI，分别展示 idle、loading、active、error 四种视图。
// 为什么这样写：用 switch 做纯映射后，页面不会被多个布尔状态打散，初学者也更容易看出状态机结构。
export function ChatSessionView({
  session,
  draft,
  onDraftChange,
  onSubmitMessage,
  isSending,
  backendConnection,
  onResetToIdle,
  onNewConversation,
}: ChatSessionViewProps) {
  switch (session.status) {
    case "idle":
      return (
        <div className="grid min-h-0 flex-1 grid-rows-[1fr_auto_1fr] px-6 py-10">
          <div className="flex w-full max-w-3xl self-end justify-self-center pb-7">
            <div className="text-left">
              <p className="mb-3 inline-flex rounded-full border bg-card px-3 py-1 text-xs font-medium text-muted-foreground shadow-sm">
                个人助手
              </p>
              <h2 className="text-3xl font-semibold leading-tight tracking-normal text-foreground">
                欢迎使用我的个人助手
              </h2>
              <p className="mt-3 max-w-xl text-sm leading-6 text-muted-foreground">
                你可以直接输入问题，也可以让它帮你整理思路、拆解任务或生成一段可执行的计划。
              </p>
            </div>
          </div>

          <div className="w-full max-w-3xl justify-self-center">
            {renderBackendHint(backendConnection)}
            <ChatComposer
              variant="centered"
              draft={draft}
              onDraftChange={onDraftChange}
              onSubmitMessage={onSubmitMessage}
              isSending={isSending}
              sessionStatus={session.status}
              backendState={backendConnection.state}
            />
          </div>

          <div className="w-full max-w-3xl justify-self-center pt-4">
            <div className="grid gap-2 text-left text-sm text-muted-foreground sm:grid-cols-3">
              {["总结一段资料", "规划学习路线", "拆解一个任务"].map((item) => (
                <div
                  key={item}
                  className="rounded-xl border bg-card/70 px-3 py-2 shadow-sm"
                >
                  {item}
                </div>
              ))}
            </div>
          </div>
        </div>
      );

    case "loading":
      return <ChatRestoringOverlay />;

    case "active":
      return (
        <>
          <ChatMessageList messages={session.messages} />
          <footer className="shrink-0 border-t bg-card p-4">
            <ChatComposer
              variant="footer"
              draft={draft}
              onDraftChange={onDraftChange}
              onSubmitMessage={onSubmitMessage}
              isSending={isSending}
              sessionStatus={session.status}
              backendState={backendConnection.state}
            />
          </footer>
        </>
      );

    case "error":
      return (
        <div className="flex min-h-0 flex-1 items-center justify-center px-4 py-8">
          <div className="w-full max-w-md rounded-lg border bg-card p-5 text-center shadow-sm">
            <h3 className="text-base font-semibold">Session unavailable</h3>
            <p className="mt-2 text-sm text-muted-foreground">{session.reason}</p>
            <div className="mt-4 flex justify-center gap-2">
              <Button type="button" variant="outline" onClick={onResetToIdle}>
                Back
              </Button>
              <Button type="button" onClick={onNewConversation}>
                New chat
              </Button>
            </div>
          </div>
        </div>
      );
  }
}
