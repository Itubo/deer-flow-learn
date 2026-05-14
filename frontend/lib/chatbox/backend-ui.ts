// 这个文件负责保存 chatbox 页面里的“后端状态展示规则”和“输入框交互规则”。
// 它不直接渲染 UI，只负责把内部状态转换成文案、颜色、placeholder 和禁用判断结果。

import type { SessionState } from "@/lib/session-machine";
import type { BackendConnectionStatus } from "@/lib/use-backend-connection";

import type { ComposerVariant } from "@/lib/chatbox/types";

export const BACKEND_START_COMMAND = "Set-Location backend; python run.py";

// 使用场景：页面头部需要把后端连接状态显示成简短中文标签时调用。
// 实现效果：把内部状态值转换成“后端已连接 / 正在检查后端 / 后端未连接”这类更适合直接展示的文案。
export function getBackendStatusLabel(
  state: BackendConnectionStatus["state"],
) {
  if (state === "available") {
    return "后端已连接";
  }

  if (state === "checking") {
    return "正在检查后端";
  }

  return "后端未连接";
}

// 使用场景：页面头部的状态文案需要根据连接结果切换颜色时调用。
// 实现效果：把三种状态分别映射成绿色、黄色和红色，帮助用户不看详情也能快速判断当前情况。
export function getBackendStatusTone(
  state: BackendConnectionStatus["state"],
) {
  if (state === "available") {
    return "text-emerald-700";
  }

  if (state === "checking") {
    return "text-amber-700";
  }

  return "text-rose-700";
}

// 使用场景：页面头部右侧需要显示“最近一次检查时间”时调用。
// 实现效果：如果已经检查过后端，就显示时间；如果还没有，就先显示当前的详细提示文本。
export function getBackendCheckedAtText(status: BackendConnectionStatus) {
  if (status.checkedAtLabel) {
    return "最近检查：" + status.checkedAtLabel;
  }

  return status.detail;
}

// 使用场景：欢迎区里的后端提示卡片需要根据状态切换背景色和边框色时调用。
// 实现效果：把“检查中”和“检查失败”分别映射到不同的提示色，避免 JSX 里直接塞一长串条件判断。
export function getBackendHintTone(state: BackendConnectionStatus["state"]) {
  return state === "checking"
    ? "border-amber-200 bg-amber-50 text-amber-900"
    : "border-rose-200 bg-rose-50 text-rose-900";
}

// 使用场景：聊天输入框需要根据所在位置和后端状态决定 placeholder 文案时调用。
// 实现效果：欢迎区输入框会显示更引导式的文案，页脚输入框则保持简短，方便用户一眼理解当前该做什么。
export function getComposerPlaceholder(
  variant: ComposerVariant,
  backendState: BackendConnectionStatus["state"],
) {
  if (variant === "centered") {
    return backendState === "unavailable"
      ? "请先启动 backend 服务，然后回来聊天..."
      : "请输入你的问题...";
  }

  return "请输入消息...";
}

// 使用场景：输入框和发送按钮都需要判断“当前是否应该暂时不可用”时调用。
// 实现效果：当消息正在发送，或者会话正处于 loading 恢复阶段时，统一返回 true，避免用户重复提交。
export function isComposerTemporarilyDisabled(
  isSending: boolean,
  sessionStatus: SessionState["status"],
) {
  return isSending || sessionStatus === "loading";
}

// 使用场景：发送按钮需要判断“当前草稿能不能提交”时调用。
// 实现效果：如果草稿为空，或者输入框本身处于临时禁用状态，就返回 true，让发送按钮保持禁用。
// 为什么这样写：把按钮可用性判断提成纯函数后，欢迎区和页脚输入框都能复用同一套规则。
export function isComposerSubmitDisabled(
  draft: string,
  isSending: boolean,
  sessionStatus: SessionState["status"],
) {
  return !draft.trim() || isComposerTemporarilyDisabled(isSending, sessionStatus);
}
