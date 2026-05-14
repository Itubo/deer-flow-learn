"use client";

// 这个文件是 chatbox 的会话控制 Hook。
// 它负责把“会话状态、URL 同步、后端会话恢复、侧边栏列表刷新、流式请求编排”收口到一个地方，
// 让页面组件只关心“当前该渲染什么”，不用自己处理底层聊天细节。
import { useCallback, useEffect, useRef, useState } from "react";

import { formatBackendError, streamChatRequest } from "@/lib/chat-api";
import type { Conversation } from "@/lib/chatbox/types";
import {
  failRestoreSession,
  getHydrationSafeInitialSession,
  getInitialSessionId,
  restoreSessionSuccess,
  startActiveSession,
  startDraftSession,
  startRestoreSession,
  type ChatMessage,
  type SessionState,
} from "@/lib/session-machine";
import {
  clearSessionUrl,
  fetchSessionConversations,
  fetchSessionMessages,
  updateSessionUrl,
} from "@/lib/chatbox/session-storage";
import { createSessionId, createUserMessage } from "@/lib/chatbox/message-helpers";
import {
  appendStreamingDelta,
  appendStreamingErrorMessage,
  appendUserMessageToSession,
  createStreamingAssistantState,
  finalizeStreamingAssistantMessage,
  upsertStreamingAssistantMessage,
  type StreamingAssistantState,
} from "@/lib/chatbox/streaming-session";

// 使用场景：ChatPage 需要统一管理 chatbox 的会话生命周期和侧边栏数据时调用。
// 实现效果：返回当前会话状态、发送状态、会话摘要列表，以及恢复会话、重置会话、发送消息这些行为函数。
// 为什么这样写：
// 1. 页面组件更适合根据状态渲染，而不是自己夹杂大量业务判断。
// 2. 会话恢复、侧边栏刷新、流式更新这三类逻辑放在一起，初学者更容易看清数据流。
export function useChatSession() {
  // idle 表示页面刚进入，还没有真正选中任何会话。
  // 这里用 hydration-safe 初始值，是为了避免服务端和客户端的初始状态不一致。
  const [session, setSession] = useState<SessionState>(
    getHydrationSafeInitialSession,
  );
  // conversations 由后端 `InMemorySaver` transcript 接口提供。
  // 这样侧边栏和会话恢复会共享同一份数据源，而不是各自维护一套本地状态。
  const [conversations, setConversations] = useState<Conversation[]>([]);
  // isSending 覆盖整段流式生命周期。
  // 只有整条流结束或出错后，输入框才重新可用，避免同一个会话并发提交多次。
  const [isSending, setIsSending] = useState(false);
  // 首次加载时只检查一次 URL 里的会话 id，避免重复恢复。
  const didCheckInitialSessionRef = useRef(false);

  // 使用场景：页面首次打开、恢复成功后，或一轮聊天结束后需要刷新侧边栏时调用。
  // 实现效果：向后端请求最新会话摘要列表，并把结果写回 React state。
  // 为什么这样写：
  // 1. 侧边栏现在完全以后端 `InMemorySaver` transcript 为准，不能再从本地消息数组倒推。
  // 2. 刷新失败时保留旧列表，可以避免短暂网络抖动把侧边栏直接清空。
  const refreshConversations = useCallback(async () => {
    try {
      const nextConversations = await fetchSessionConversations();
      setConversations(nextConversations);
    } catch {
      // 这里故意保留旧的 conversations。
      // 因为侧边栏只是一份摘要信息，加载失败时维持旧 UI 往往比瞬间清空更稳定。
    }
  }, []);

  // 使用场景：我们已经知道当前会话 id，需要基于旧消息数组做一次更新时调用。
  // 实现效果：如果当前处于 active 且 id 匹配，就把更新结果写回 React state。
  // 为什么这样写：
  // 1. 这样可以避免每个调用方都自己写一遍“先判断 active，再 setSession”的样板逻辑。
  // 2. 这里不再写 localStorage，因为真正可恢复的历史已经交给后端 `InMemorySaver` 统一保存。
  const updateSessionMessages = useCallback(
    (
      sessionId: string,
      update: (messages: ChatMessage[]) => ChatMessage[],
    ) => {
      setSession((current) => {
        if (current.status !== "active" || current.id !== sessionId) {
          return current;
        }

        return {
          ...current,
          messages: update(current.messages),
        };
      });
    },
    [],
  );

  // 使用场景：用户第一次发送消息，或者后续想显式创建一个新会话时调用。
  // 实现效果：同步 URL，并把页面状态切到空的 active 会话。
  // 为什么这样写：
  // 1. 当前后端没有单独的“创建会话”接口，所以仍然由前端先生成并持有 `thread_id`。
  // 2. 只同步 URL，不提前向后端创建空会话，可以避免产生大量没有消息的空 transcript。
  const activateSession = useCallback(
    (id: string, mode: "push" | "replace" = "push") => {
      updateSessionUrl(id, mode);
      setSession(startActiveSession(id));
      return id;
    },
    [],
  );

  // 使用场景：用户从 URL、历史记录或侧边栏中进入一个已有会话时调用。
  // 实现效果：先把状态切到 loading，再让后续 effect 去异步读取后端 transcript。
  // 为什么这样写：
  // 1. 先进入 loading，页面才能明确告诉用户“正在恢复会话”。
  // 2. 恢复历史是异步过程，不应该直接假定后端一定能成功返回会话数据。
  const restoreSession = useCallback(
    (id: string, mode: "push" | "replace" = "push") => {
      updateSessionUrl(id, mode);
      setSession(startRestoreSession(id));
    },
    [],
  );

  useEffect(() => {
    void refreshConversations();
  }, [refreshConversations]);

  useEffect(() => {
    if (didCheckInitialSessionRef.current) {
      return;
    }

    didCheckInitialSessionRef.current = true;
    const initialSessionId = getInitialSessionId(
      window.location.pathname,
      window.location.search,
      null,
    );

    if (initialSessionId) {
      setSession(startRestoreSession(initialSessionId));
    }
  }, []);

  useEffect(() => {
    // 浏览器前进后退时，URL 里的 `/c/{sessionId}` 或旧版 `?session=` 可能变化。
    // 这里监听 popstate，保证页面状态能跟地址栏重新对齐。
    function handlePopState() {
      const sessionId = getInitialSessionId(
        window.location.pathname,
        window.location.search,
        null,
      );
      setSession(sessionId ? startRestoreSession(sessionId) : { status: "idle" });
    }

    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    if (session.status !== "loading") {
      return;
    }

    let ignore = false;
    updateSessionUrl(session.id, "replace");

    fetchSessionMessages(session.id)
      .then((messages) => {
        if (ignore) {
          return;
        }

        setSession(restoreSessionSuccess(session.id, messages));
        void refreshConversations();
      })
      .catch((error: unknown) => {
        if (ignore) {
          return;
        }

        clearSessionUrl();
        setSession(failRestoreSession(formatBackendError(error)));
      });

    return () => {
      ignore = true;
    };
  }, [refreshConversations, session]);

  // 使用场景：用户主动退出当前会话，或者恢复失败后回到初始聊天页时调用。
  // 实现效果：把 URL 切回根路径 `/`，并把界面切回草稿/空闲状态。
  const resetToIdle = useCallback(() => {
    clearSessionUrl();
    setSession(startDraftSession());
  }, []);

  // 使用场景：用户刚提交消息，或后端已经发来了“回复开始”事件时调用。
  // 实现效果：先放入一条 pending assistant 消息，占住后续更新的位置。
  // 为什么这样写：
  // 1. 用户提交后到第一段正文到达前，可能会等待后端调模型。
  // 2. 如果这里什么都不做，页面会在一段时间内毫无变化，用户容易误以为没有开始流式。
  // 3. 后续 `onDelta` 会继续更新这同一条消息，而不是每个 chunk 新建一个气泡。
  const primeStreamingAssistantMessage = useCallback(
    (sessionId: string, streamingState: StreamingAssistantState) => {
      updateSessionMessages(sessionId, (messages) =>
        upsertStreamingAssistantMessage(messages, streamingState),
      );
    },
    [updateSessionMessages],
  );

  // 使用场景：每收到一段 SSE `delta.content` 时调用。
  // 实现效果：累计新的 streamedContent，并把同一条 assistant 消息更新成更长的版本。
  // 为什么这样写：
  // 1. 流式聊天的视觉效果应该是“同一条消息在变长”，而不是不断新增小气泡。
  // 2. 这里返回新的 streamingState，是为了让上层继续保存最新累计内容。
  const handleStreamingDelta = useCallback(
    (
      sessionId: string,
      streamingState: StreamingAssistantState,
      textChunk: string,
    ) => {
      const nextStreamingState = appendStreamingDelta(streamingState, textChunk);
      updateSessionMessages(sessionId, (messages) =>
        upsertStreamingAssistantMessage(messages, nextStreamingState),
      );
      return nextStreamingState;
    },
    [updateSessionMessages],
  );

  // 使用场景：用户在输入框提交一条消息时调用。
  // 实现效果：
  // 1. 创建或复用会话 id。
  // 2. 立即插入用户消息。
  // 3. 立即插入一个 pending 助手气泡，告诉用户正在请求后台。
  // 4. 发起 `/chat/stream` 流式请求。
  // 5. 根据 `onStart / onDelta / onDone` 持续更新 assistant 消息。
  // 6. 出错时把占位气泡改成错误提示，并刷新侧边栏。
  //
  // 为什么这样写：
  // - 用户消息要先乐观显示，不必等后端回包。
  // - `thread_id` 要在第一次发送前确定，这样同一会话的后续请求才能命中后端记忆。
  // - 页面内展示继续依赖流式过程即时更新，而真正可恢复的历史则在后端流结束时落进 `InMemorySaver`。
  const sendMessage = useCallback(
    async (text: string) => {
      const message = text.trim();
      if (!message || isSending || session.status === "loading") {
        return;
      }

      const sessionId =
        session.status === "active" ? session.id : activateSession(createSessionId());
      const userMessage = createUserMessage(message);

      setSession((current) =>
        appendUserMessageToSession(current, sessionId, userMessage),
      );
      setIsSending(true);

      let streamingState = createStreamingAssistantState();
      primeStreamingAssistantMessage(sessionId, streamingState);

      try {
        await streamChatRequest(message, sessionId, {
          onStart() {
            primeStreamingAssistantMessage(sessionId, streamingState);
          },
          onDelta(textChunk) {
            streamingState = handleStreamingDelta(
              sessionId,
              streamingState,
              textChunk,
            );
          },
          onDone() {
            updateSessionMessages(sessionId, (messages) =>
              finalizeStreamingAssistantMessage(messages, streamingState),
            );
            void refreshConversations();
          },
        });
      } catch (error) {
        const detail = formatBackendError(error);
        updateSessionMessages(sessionId, (messages) =>
          appendStreamingErrorMessage(messages, streamingState, detail),
        );
        void refreshConversations();
      } finally {
        setIsSending(false);
      }
    },
    [
      activateSession,
      handleStreamingDelta,
      isSending,
      primeStreamingAssistantMessage,
      refreshConversations,
      session,
      updateSessionMessages,
    ],
  );

  return {
    session,
    conversations,
    isSending,
    restoreSession,
    resetToIdle,
    sendMessage,
  };
}
