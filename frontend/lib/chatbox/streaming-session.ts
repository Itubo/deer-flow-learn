// 这个文件专门负责“流式会话中的消息数组如何变化”。
// 它不直接依赖 React Hook，也不直接写 localStorage，只负责把输入数据转换成新的消息数组或流式上下文。

import type { ChatMessage, SessionState } from "@/lib/session-machine";

import { createAssistantMessage, createMessageId, currentTime } from "@/lib/chatbox/message-helpers";

export type StreamingAssistantState = {
  assistantMessageId: string;
  assistantTime: string;
  streamedContent: string;
  hasReceivedDelta: boolean;
};

// 使用场景：需要把流式上下文转换成真正的 assistant 消息时调用。
// 实现效果：在第一段正文到达前返回 pending，让页面显示“正在请求后台”；一旦有正文，就清掉临时状态。
//
// 传参方式：
// - `streamingState`：传当前这一轮助手回复的流式上下文，里面会累计已经收到的正文。
//
// 返回结果：
// - 返回 `pending` 或 `undefined`。
// - 上层会把这个值写进 ChatMessage.status，消息列表再决定具体怎么渲染。
function getStreamingAssistantStatus(
  streamingState: StreamingAssistantState,
): ChatMessage["status"] {
  return streamingState.streamedContent ? undefined : "pending";
}

// 使用场景：一次新的流式助手回复刚开始时调用。
// 实现效果：创建本轮流式回复需要的上下文对象，里面包含固定的助手消息 id、显示时间，以及后续逐步累积的文本状态。
//
// 返回结果：
// - 返回 `StreamingAssistantState`。
// - 上层会在整个 SSE 生命周期内复用这个对象，而不是每次 delta 都重新创建一套状态。
export function createStreamingAssistantState(): StreamingAssistantState {
  return {
    assistantMessageId: createMessageId("assistant"),
    assistantTime: currentTime(),
    streamedContent: "",
    hasReceivedDelta: false,
  };
}

// 使用场景：发送消息前，先把用户消息插入当前会话时调用。
// 实现效果：如果当前已经是目标 active 会话，就直接追加用户消息；否则先构造 active 会话再追加。
//
// 传参方式：
// - `session`：传当前页面里的 `SessionState`。
// - `sessionId`：传本轮发送要落到的会话 id。
// - `userMessage`：传已经构造好的用户消息对象。
//
// 返回结果：
// - 返回新的 `SessionState`。
// - 返回值一定是 `active` 状态，并且已经包含追加后的用户消息列表。
export function appendUserMessageToSession(
  session: SessionState,
  sessionId: string,
  userMessage: ChatMessage,
): SessionState {
  const activeSession =
    session.status === "active" && session.id === sessionId
      ? session
      : { status: "active" as const, id: sessionId, messages: [] };

  return {
    ...activeSession,
    messages: [...activeSession.messages, userMessage],
  };
}

// 使用场景：收到一段新的流式 delta 文本时调用。
// 实现效果：返回更新后的流式上下文，把当前增量文本累加到 `streamedContent`，并标记已经收到正文。
//
// 传参方式：
// - `state`：传当前流式上下文。
// - `textChunk`：传本次新增的一小段正文文本。
//
// 返回结果：
// - 返回新的 `StreamingAssistantState`。
// - 上层会用这个返回值覆盖旧上下文，再继续驱动消息列表更新。
export function appendStreamingDelta(
  state: StreamingAssistantState,
  textChunk: string,
): StreamingAssistantState {
  return {
    ...state,
    streamedContent: state.streamedContent + textChunk,
    hasReceivedDelta: true,
  };
}

// 使用场景：页面需要把当前累计好的 assistant 文本写回消息数组时调用。
// 实现效果：如果这条 assistant 消息还不存在，就先插入；如果已经存在，就只更新同一条消息的 content。
//
// 传参方式：
// - `messages`：传当前会话的消息数组。
// - `streamingState`：传当前流式上下文，里面包含固定的 assistantMessageId、assistantTime 和完整 streamedContent。
//
// 返回结果：
// - 返回新的消息数组。
// - 返回值里始终只会维护一条本轮 assistant 消息，不会因为多次 delta 产生多条重复气泡。
export function upsertStreamingAssistantMessage(
  messages: ChatMessage[],
  streamingState: StreamingAssistantState,
): ChatMessage[] {
  const existingIndex = messages.findIndex(
    (message) => message.id === streamingState.assistantMessageId,
  );
  const status = getStreamingAssistantStatus(streamingState);

  if (existingIndex === -1) {
    return [
      ...messages,
      {
        id: streamingState.assistantMessageId,
        role: "assistant",
        content: streamingState.streamedContent,
        time: streamingState.assistantTime,
        status,
      },
    ];
  }

  return messages.map((message) =>
    message.id === streamingState.assistantMessageId
      ? { ...message, content: streamingState.streamedContent, status }
      : message,
  );
}

// 使用场景：流式请求正常结束时调用，尤其是后端只发了开始/结束事件但没有任何正文的边界情况。
// 实现效果：如果已经收到正文，就保持原消息不变；如果只剩一个 pending 占位，就把它改成明确的空回复提示。
//
// 传参方式：
// - `messages`：传当前会话的消息数组。
// - `streamingState`：传本轮流式上下文，用来定位前面创建的占位 assistant 消息。
//
// 返回结果：
// - 返回新的消息数组。
// - 上层通常在 `onDone` 中调用，避免请求结束后界面还停留在“正在请求后台”。
export function finalizeStreamingAssistantMessage(
  messages: ChatMessage[],
  streamingState: StreamingAssistantState,
): ChatMessage[] {
  if (streamingState.hasReceivedDelta) {
    return messages;
  }

  return messages.map((message) =>
    message.id === streamingState.assistantMessageId
      ? { ...message, content: "后台没有返回内容。", status: undefined }
      : message,
  );
}

// 使用场景：流式请求失败后，需要把错误展示到当前会话里时调用。
// 实现效果：如果正文还没到达，就把 pending 占位改成错误气泡；如果已经输出了一部分正文，就额外追加中断提示。
//
// 传参方式：
// - `messages`：传当前会话已有的消息数组。
// - `streamingState`：传当前流式上下文，用来判断是否已经收到过正文。
// - `detail`：传最终要展示给用户的错误原因文本。
//
// 返回结果：
// - 返回展示错误后的新消息数组。
export function appendStreamingErrorMessage(
  messages: ChatMessage[],
  streamingState: StreamingAssistantState,
  detail: string,
): ChatMessage[] {
  const content =
    (streamingState.hasReceivedDelta ? "流式输出中断：" : "请求失败：") +
    detail;

  if (!streamingState.hasReceivedDelta) {
    const existingIndex = messages.findIndex(
      (message) => message.id === streamingState.assistantMessageId,
    );

    if (existingIndex !== -1) {
      return messages.map((message) =>
        message.id === streamingState.assistantMessageId
          ? { ...message, content, status: undefined }
          : message,
      );
    }
  }

  return [
    ...messages,
    createAssistantMessage(content),
  ];
}
