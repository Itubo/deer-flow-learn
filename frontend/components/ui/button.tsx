import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

// 使用 class-variance-authority 管理 Button 的样式变体。
// 这样调用方只需要传 variant、size，不需要在业务组件里重复拼接 Tailwind class。
const buttonVariants = cva(
  // 所有按钮共享的基础样式：
  // inline-flex 保证图标和文字可以水平居中；focus-visible 提供键盘可访问性焦点样式；
  // disabled 相关 class 让禁用按钮不响应鼠标事件并降低透明度。
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      // variant 控制按钮语义和视觉层级。
      // default 用于主要操作；ghost 用于工具栏图标按钮；outline/secondary 用于次级操作。
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-primary/90",
        ghost: "hover:bg-accent hover:text-accent-foreground",
        outline:
          "border border-input bg-background hover:bg-accent hover:text-accent-foreground",
        secondary: "bg-secondary text-secondary-foreground hover:bg-secondary/80",
      },
      // size 控制按钮尺寸。
      // icon 固定为正方形，适合只放 lucide 图标的按钮。
      size: {
        default: "h-10 px-4 py-2",
        icon: "h-10 w-10",
        sm: "h-9 rounded-md px-3",
      },
    },
    // 默认按钮是主按钮、标准尺寸；调用方不传参数时也有稳定外观。
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  },
);

// ButtonProps 继承原生 button 属性，所以 onClick、type、aria-label 等属性都可以直接透传。
// VariantProps<typeof buttonVariants> 让 variant 和 size 获得类型提示。
export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  // asChild 来自 Radix Slot 模式：
  // 为 true 时不会渲染真实 button，而是把样式和属性合并到子元素上，适合 Link 等场景。
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    // 根据 asChild 决定最终渲染 Radix Slot 还是原生 button。
    // 这是 shadcn/ui 常用写法，可以保证组件既有统一样式，又能灵活组合。
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  },
);
Button.displayName = "Button";

export { Button, buttonVariants };
