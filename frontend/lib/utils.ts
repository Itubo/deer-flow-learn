// 这个文件放项目里跨页面都会复用的小工具函数。
// 当前这里只保留 `cn(...)`，用来合并 Tailwind className，避免组件里重复写样式拼接逻辑。

import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
