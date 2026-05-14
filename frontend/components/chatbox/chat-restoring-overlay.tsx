import { cn } from "@/lib/utils";

// 这个组件负责渲染恢复会话时的遮罩层。
// 它不会显示真实消息，只会画出消息列表的“影子”，让用户知道页面正在恢复内容。

const shadowMessages = [
  { align: "left", avatar: true, lines: ["w-4/5", "w-2/3"] },
  { align: "right", avatar: false, lines: ["w-3/5"] },
  { align: "left", avatar: true, lines: ["w-5/6", "w-1/2"] },
] as const;

// 使用场景：session.status 为 loading，历史消息还在恢复中时调用。
// 实现效果：渲染一个覆盖聊天区域的遮罩层，并用消息气泡阴影动画提示“正在恢复”。
export function ChatRestoringOverlay() {
  return (
    <div className="relative min-h-0 flex-1 overflow-hidden">
      {/* 底层保留聊天列表的空间感，避免 loading 和 active 切换时页面高度跳动。 */}
      <div
        className="pointer-events-none mx-auto flex h-full w-full max-w-4xl flex-col gap-5 px-4 py-6 opacity-25"
        aria-hidden="true"
      >
        {shadowMessages.map((message, index) => (
          <div
            key={`restore-background-${index}`}
            className={cn("flex gap-3", message.align === "right" && "justify-end")}
          >
            {message.avatar && (
              <div className="size-9 shrink-0 rounded-md bg-muted" />
            )}
            <div className="w-full max-w-2xl rounded-lg border bg-card p-4 shadow-sm">
              <div className="space-y-3">
                {message.lines.map((width, lineIndex) => (
                  <div
                    key={`${width}-${lineIndex}`}
                    className={cn("h-3 rounded bg-muted", width)}
                  />
                ))}
              </div>
            </div>
            {!message.avatar && (
              <div className="size-9 shrink-0 rounded-md border bg-card" />
            )}
          </div>
        ))}
      </div>

      {/* 上层遮罩挡住尚未恢复完成的内容，同时用气泡阴影动画表达“正在加载”。 */}
      <div className="absolute inset-0 z-10 flex items-center justify-center bg-background/80 px-4 backdrop-blur-sm">
        <div
          className="w-full max-w-3xl space-y-4"
          role="status"
          aria-live="polite"
        >
          <p className="sr-only">正在恢复会话...</p>
          {shadowMessages.map((message, index) => (
            <div
              key={`restore-overlay-${index}`}
              className={cn("flex gap-3", message.align === "right" && "justify-end")}
              style={{ animationDelay: `${index * 120}ms` }}
            >
              {message.avatar && (
                <div className="size-9 shrink-0 animate-pulse rounded-md bg-primary/15 shadow-md shadow-primary/10" />
              )}
              <div
                className={cn(
                  "w-full max-w-2xl animate-pulse rounded-lg border bg-card/95 p-4 shadow-lg shadow-primary/10",
                  message.align === "right" && "max-w-xl",
                )}
              >
                <div className="space-y-3">
                  {message.lines.map((width, lineIndex) => (
                    <div
                      key={`${width}-${lineIndex}`}
                      className={cn("h-3 rounded bg-muted", width)}
                    />
                  ))}
                </div>
              </div>
              {!message.avatar && (
                <div className="size-9 shrink-0 animate-pulse rounded-md border bg-card shadow-md shadow-primary/10" />
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
