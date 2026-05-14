"use client";

import * as React from "react";
import * as ScrollAreaPrimitive from "@radix-ui/react-scroll-area";
import { cn } from "@/lib/utils";

// ScrollArea 是对 Radix ScrollArea 的二次封装。
// 业务组件使用它时不需要直接关心 Root、Viewport、Scrollbar、Thumb 等底层结构。
const ScrollArea = React.forwardRef<
  React.ElementRef<typeof ScrollAreaPrimitive.Root>,
  React.ComponentPropsWithoutRef<typeof ScrollAreaPrimitive.Root>
>(({ className, children, ...props }, ref) => (
  <ScrollAreaPrimitive.Root
    ref={ref}
    // relative/overflow-hidden 是 Radix ScrollArea 的常见外层样式，
    // 调用方传入的 className 会通过 cn 合并进来，例如 h-full、flex-1、p-3。
    className={cn("relative overflow-hidden", className)}
    {...props}
  >
    {/* Viewport 是真正承载滚动内容的区域，必须占满 Root 才能让滚动高度计算正确。 */}
    <ScrollAreaPrimitive.Viewport className="h-full w-full rounded-[inherit]">
      {children}
    </ScrollAreaPrimitive.Viewport>
    {/* 默认渲染垂直滚动条；如果未来需要横向滚动，也可以手动使用 ScrollBar orientation="horizontal"。 */}
    <ScrollBar />
    {/* Corner 用于同时存在横向和纵向滚动条时填补右下角空白。 */}
    <ScrollAreaPrimitive.Corner />
  </ScrollAreaPrimitive.Root>
));
ScrollArea.displayName = ScrollAreaPrimitive.Root.displayName;

// ScrollBar 单独封装，是为了保持和 shadcn/ui 组件结构一致。
// orientation 会影响滚动条方向和尺寸 class。
const ScrollBar = React.forwardRef<
  React.ElementRef<typeof ScrollAreaPrimitive.ScrollAreaScrollbar>,
  React.ComponentPropsWithoutRef<typeof ScrollAreaPrimitive.ScrollAreaScrollbar>
>(({ className, orientation = "vertical", ...props }, ref) => (
  <ScrollAreaPrimitive.ScrollAreaScrollbar
    ref={ref}
    orientation={orientation}
    className={cn(
      "flex touch-none select-none transition-colors",
      // 垂直滚动条占满高度，并在左侧留透明边框，让滚动条视觉上更细。
      orientation === "vertical" &&
        "h-full w-2.5 border-l border-l-transparent p-[1px]",
      // 横向滚动条占满宽度，高度较小，并在上方留透明边框。
      orientation === "horizontal" &&
        "h-2.5 flex-col border-t border-t-transparent p-[1px]",
      className,
    )}
    {...props}
  >
    {/* Thumb 是用户实际看到和拖动的滚动条滑块。 */}
    <ScrollAreaPrimitive.ScrollAreaThumb className="relative flex-1 rounded-full bg-border" />
  </ScrollAreaPrimitive.ScrollAreaScrollbar>
));
ScrollBar.displayName = ScrollAreaPrimitive.ScrollAreaScrollbar.displayName;

export { ScrollArea, ScrollBar };
