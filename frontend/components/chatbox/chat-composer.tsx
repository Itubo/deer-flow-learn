import {
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
  useEffect,
  useRef,
} from "react";
import { Plus, Send } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import {
  getComposerPlaceholder,
  isComposerSubmitDisabled,
  isComposerTemporarilyDisabled,
} from "@/lib/chatbox/backend-ui";
import type { ComposerVariant } from "@/lib/chatbox/types";
import type { SessionState } from "@/lib/session-machine";
import type { BackendConnectionStatus } from "@/lib/use-backend-connection";
import { cn } from "@/lib/utils";

// 这个组件负责渲染聊天输入框。
// 欢迎区的居中输入框和聊天页底部输入框共用它，这样发送规则和禁用规则只需要维护一份。

const DRAFT_TEXTAREA_MAX_HEIGHT = 160;

type ChatComposerProps = {
  variant: ComposerVariant;
  draft: string;
  onDraftChange: (value: string) => void;
  onSubmitMessage: () => void | Promise<void>;
  isSending: boolean;
  sessionStatus: SessionState["status"];
  backendState: BackendConnectionStatus["state"];
};

// 使用场景：输入框内容变化、草稿被清空或切换会话视图后调用。
// 实现效果：根据文本内容自动调整 textarea 高度；超过上限时固定高度并显示右侧滚动条。
// 为什么这样写：把高度调整逻辑放在输入框组件内部，父组件就只需要管理“文字内容”，不用操心 DOM 细节。
function resizeDraftTextarea(textarea: HTMLTextAreaElement) {
  textarea.style.height = "auto";

  const nextHeight = Math.min(
    textarea.scrollHeight,
    DRAFT_TEXTAREA_MAX_HEIGHT,
  );
  textarea.style.height = `${nextHeight}px`;
  textarea.style.overflowY =
    textarea.scrollHeight > DRAFT_TEXTAREA_MAX_HEIGHT ? "auto" : "hidden";
}

// 使用场景：用户在 textarea 中按键时调用。
// 实现效果：Enter 直接提交表单发送消息；Shift+Enter 保留默认换行，方便输入多行内容。
function shouldSubmitFromKeyboard(
  event: ReactKeyboardEvent<HTMLTextAreaElement>,
) {
  return (
    event.key === "Enter" &&
    !event.shiftKey &&
    !event.nativeEvent.isComposing
  );
}

// 使用场景：欢迎区和聊天页都需要展示输入框时，由父组件渲染。
// 实现效果：根据 variant 切换外观，但始终复用同一套输入、禁用和提交逻辑。
// 为什么这样写：欢迎区和页脚本质上都是“发消息”，只是布局不同，复用同一个组件更容易让初学者看清公共行为。
export function ChatComposer({
  variant,
  draft,
  onDraftChange,
  onSubmitMessage,
  isSending,
  sessionStatus,
  backendState,
}: ChatComposerProps) {
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    if (textareaRef.current) {
      resizeDraftTextarea(textareaRef.current);
    }
  }, [draft, variant]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (isComposerSubmitDisabled(draft, isSending, sessionStatus)) {
      return;
    }

    await onSubmitMessage();
  }

  function handleKeyDown(event: ReactKeyboardEvent<HTMLTextAreaElement>) {
    if (!shouldSubmitFromKeyboard(event)) {
      return;
    }

    event.preventDefault();
    event.currentTarget.form?.requestSubmit();
  }

  return (
    <form
      className={cn(
        "flex gap-3",
        variant === "centered"
          ? "items-start rounded-[28px] border bg-card px-4 py-2 shadow-lg shadow-slate-200/80 ring-1 ring-border/60 transition-shadow focus-within:shadow-xl"
          : "mx-auto w-full max-w-4xl items-end",
      )}
      onSubmit={handleSubmit}
    >
      {variant === "centered" && (
        <span className="mt-1.5 flex size-10 shrink-0 items-center justify-center self-start rounded-full text-foreground">
          <Plus className="size-5" />
        </span>
      )}

      <Textarea
        ref={textareaRef}
        value={draft}
        onChange={(event) => {
          onDraftChange(event.target.value);
          resizeDraftTextarea(event.currentTarget);
        }}
        onKeyDown={handleKeyDown}
        placeholder={getComposerPlaceholder(variant, backendState)}
        className={cn(
          "max-h-40 min-h-12 resize-none overflow-y-hidden",
          variant === "centered" &&
            "border-0 bg-transparent px-1 py-3 text-base shadow-none focus-visible:ring-0",
        )}
        rows={1}
        disabled={isComposerTemporarilyDisabled(isSending, sessionStatus)}
      />

      <Button
        type="submit"
        size="icon"
        aria-label="Send message"
        className={cn(
          variant === "centered" &&
            "mt-1.5 size-10 shrink-0 self-start rounded-full bg-secondary text-secondary-foreground hover:bg-accent",
        )}
        disabled={isComposerSubmitDisabled(draft, isSending, sessionStatus)}
      >
        <Send />
      </Button>
    </form>
  );
}
