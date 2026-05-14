import * as React from "react";
import { cn } from "@/lib/utils";

// TextareaProps 直接继承原生 textarea 属性。
// 因此 value、onChange、placeholder、rows、disabled 等都可以由调用方传入。
export interface TextareaProps
  extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {}

// Textarea 是一个带 shadcn/ui 风格的基础输入组件。
// 使用 forwardRef 是为了兼容表单库或父组件直接 focus 输入框的场景。
const Textarea = React.forwardRef<HTMLTextAreaElement, TextareaProps>(
  ({ className, ...props }, ref) => {
    return (
      <textarea
        className={cn(
          // 基础样式说明：
          // min-h-[80px] 给普通多行输入提供默认高度；
          // border/bg/placeholder/focus-visible 这些 class 统一输入框视觉状态；
          // disabled 样式让禁用状态在鼠标和视觉上都明确。
          "flex min-h-[80px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50",
          // 调用方传入的 className 放在后面合并，可覆盖默认高度等局部样式。
          className,
        )}
        ref={ref}
        {...props}
      />
    );
  },
);
Textarea.displayName = "Textarea";

export { Textarea };
