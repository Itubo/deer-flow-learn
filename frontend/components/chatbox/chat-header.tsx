import { ChevronLeft, ChevronRight, Menu } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  getBackendCheckedAtText,
  getBackendStatusLabel,
  getBackendStatusTone,
} from "@/lib/chatbox/backend-ui";
import type { BackendConnectionStatus } from "@/lib/use-backend-connection";
import { cn } from "@/lib/utils";

// 这个组件负责渲染聊天页面顶部栏。
// 它只展示标题、接口地址、后端状态和折叠按钮，不直接持有聊天业务状态。

type HeaderBackendConnection = BackendConnectionStatus & {
  endpoint: string;
  refresh: () => Promise<void>;
};

type ChatHeaderProps = {
  activeTitle: string;
  sidebarOpen: boolean;
  backendConnection: HeaderBackendConnection;
  onToggleSidebar: () => void;
};

// 使用场景：页面主区域需要展示顶部导航和后端连接状态时调用。
// 实现效果：渲染桌面/移动端共用的头部区域，并提供折叠会话列表和刷新后端检查的入口。
export function ChatHeader({
  activeTitle,
  sidebarOpen,
  backendConnection,
  onToggleSidebar,
}: ChatHeaderProps) {
  const backendStatusLabel = getBackendStatusLabel(backendConnection.state);
  const backendStatusTone = getBackendStatusTone(backendConnection.state);

  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b bg-card px-4">
      <div className="flex min-w-0 items-center gap-2">
        <Button
          size="icon"
          variant="ghost"
          className="md:hidden"
          aria-label="Toggle threads"
          onClick={onToggleSidebar}
        >
          <Menu />
        </Button>
        <Button
          size="icon"
          variant="ghost"
          className="hidden md:inline-flex"
          aria-label={sidebarOpen ? "Collapse threads" : "Expand threads"}
          onClick={onToggleSidebar}
        >
          {sidebarOpen ? <ChevronLeft /> : <ChevronRight />}
        </Button>
        <div className="min-w-0">
          <h2 className="truncate text-base font-semibold">{activeTitle}</h2>
          <p className="text-xs text-muted-foreground">
            POST {backendConnection.endpoint}/chat
          </p>
        </div>
      </div>

      <div className="flex shrink-0 items-center gap-3">
        <div className="hidden text-right sm:block">
          <p className={cn("text-xs font-medium", backendStatusTone)}>
            {backendStatusLabel}
          </p>
          <p className="text-[11px] text-muted-foreground">
            {getBackendCheckedAtText(backendConnection)}
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => void backendConnection.refresh()}
          disabled={backendConnection.state === "checking"}
        >
          {backendConnection.state === "checking" ? "检查中" : "刷新连接"}
        </Button>
      </div>
    </header>
  );
}
