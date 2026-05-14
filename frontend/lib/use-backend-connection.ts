"use client";

// 这个文件是“后端连接状态”专用 Hook。
// 它负责检查后端是否可用、定时轮询健康状态，并把结果整理成页面能直接渲染的状态对象。

import { useCallback, useEffect, useState } from "react";

import {
  API_BASE_URL,
  fetchBackendHealth,
  formatBackendError,
  type BackendHealthResponse,
} from "@/lib/chat-api";

export type BackendConnectionStatus = {
  // state 用来告诉页面“当前是正在检查、已经连上，还是连接失败”。
  state: "checking" | "available" | "unavailable";
  // summary 是一行短提示，适合放在页面头部。
  summary: string;
  // detail 是更完整的说明，适合放在页面提示区里。
  detail: string;
  // activeAgent 方便页面知道当前后端真正跑的是哪种 agent。
  activeAgent: string | null;
  // checkedAtLabel 用来显示“最近一次检查是什么时间”。
  checkedAtLabel: string | null;
};

const POLL_INTERVAL_MS = 15000;

// 使用场景：聊天页需要展示“后端有没有启动、当前连接的是哪个地址、当前 agent 是什么”时调用。
// 实现效果：页面挂载后自动检查后端健康状态，并定时轮询；同时暴露 refresh，方便手动重新检查连接。
export function useBackendConnection() {
  const [status, setStatus] = useState<BackendConnectionStatus>(
    createCheckingStatus,
  );

  // 使用场景：页面首次加载后、用户点击“刷新连接”按钮时调用。
  // 实现效果：执行一次完整的健康检查，并把结果转换成页面能直接渲染的状态对象。
  const refresh = useCallback(async () => {
    setStatus(createCheckingStatus());
    setStatus(await checkBackendConnection());
  }, []);

  useEffect(() => {
    let disposed = false;

    async function syncBackendConnection() {
      const nextStatus = await checkBackendConnection();
      if (!disposed) {
        setStatus(nextStatus);
      }
    }

    void syncBackendConnection();
    // 定时检查后端状态
    const timer = window.setInterval(() => {
      void syncBackendConnection();
    }, POLL_INTERVAL_MS);

    return () => {
      disposed = true;
      window.clearInterval(timer);
    };
  }, []);

  // 返回一个对象，包含后端状态，后端地址，手动刷新函数
  return {
    ...status,
    endpoint: API_BASE_URL,
    refresh,
  };
}

// 使用场景：Hook 内部需要执行一次真正的后端检查时调用。
// 实现效果：把“请求 /health”和“把结果转成页面状态”这两步封装起来，避免 Hook 里重复写 try/catch。
async function checkBackendConnection(): Promise<BackendConnectionStatus> {
  try {
    const health = await fetchBackendHealth();
    return buildAvailableStatus(health);
  } catch (error) {
    return buildUnavailableStatus(formatBackendError(error));
  }
}

// 使用场景：页面刚挂载、用户点击刷新、或者定时检查刚开始时调用。
// 实现效果：返回一个统一的“正在检查后端”状态，让界面先给出明确反馈，而不是空着不动。
function createCheckingStatus(): BackendConnectionStatus {
  return {
    state: "checking",
    summary: "正在检查后端连接状态",
    detail: `目标地址：${API_BASE_URL}`,
    activeAgent: null,
    checkedAtLabel: null,
  };
}

// 使用场景：/health 请求成功后调用。
// 实现效果：把后端返回的 agent 摘要转换成页面头部和提示区需要的状态对象。
function buildAvailableStatus(
  health: BackendHealthResponse,
): BackendConnectionStatus {
  const activeAgent = health.active_agent ?? null;
  const modelLabel = health.llm_model
    ? `，模型：${health.llm_model}`
    : "，当前使用本地兜底回复";

  return {
    state: "available",
    summary: `后端已连接：${activeAgent ?? "Agent 未初始化"}`,
    detail: `目标地址：${API_BASE_URL}，模式：${health.agent_mode ?? "unknown"}${modelLabel}`,
    activeAgent,
    checkedAtLabel: currentTimeLabel(),
  };
}

// 使用场景：/health 请求失败、网络断开、或者后端服务没有启动时调用。
// 实现效果：返回一个统一的“连接失败”状态，并顺带给出最常用的本地启动提示。
function buildUnavailableStatus(message: string): BackendConnectionStatus {
  return {
    state: "unavailable",
    summary: "后端未连接",
    detail: `${message} 请在 backend 目录执行 python run.py。`,
    activeAgent: null,
    checkedAtLabel: currentTimeLabel(),
  };
}

// 使用场景：构造 available 或 unavailable 状态时调用。
// 实现效果：生成一个适合界面展示的中文时间字符串，告诉用户“这次检查是什么时间完成的”。
function currentTimeLabel() {
  return new Intl.DateTimeFormat("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  }).format(new Date());
}
