// 这个文件是前端的接口通信层。
// 它专门负责“前端如何调用后端接口”，包括普通聊天请求、流式聊天请求、健康检查，以及 SSE/HTTP 错误解析。
// 这样页面组件和 Hook 只需要关心“什么时候发请求、拿到结果后怎么更新状态”，不需要自己重复写 fetch 和协议解析细节。

import type { Conversation } from "@/lib/chatbox/types";
import type { ChatMessage } from "@/lib/session-machine";

export type ChatResponse = {
  message: string;
  thread_id: string;
  role: "assistant";
};

export type ChatStreamChunk = {
  id: string;
  object: "chat.completion.chunk";
  created: number;
  model: string;
  choices: Array<{
    index: number;
    delta: {
      role?: "assistant";
      content?: string;
    };
    finish_reason: string | null;
  }>;
};

export type StreamChatHandlers = {
  onStart?: (chunk: ChatStreamChunk) => void;
  onDelta?: (textChunk: string, chunk: ChatStreamChunk) => void;
  onDone?: () => void;
  onError?: (message: string) => void;
};

export type BackendHealthResponse = {
  status: string;
  agent_mode?: string;
  llm_model?: string | null;
  llm_provider?: string;
  active_agent?: string | null;
};

export type SessionTranscriptResponse = {
  thread_id: string;
  messages: ChatMessage[];
};

export type ConversationListResponse = {
  conversations: Conversation[];
};

type ChatRequestPayload = {
  message: string;
  thread_id: string;
};

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export const CHAT_ENDPOINT = `${API_BASE_URL}/chat`;
export const CHAT_STREAM_ENDPOINT = `${API_BASE_URL}/chat/stream`;
export const CHAT_SESSIONS_ENDPOINT = `${API_BASE_URL}/chat/sessions`;
export const HEALTH_ENDPOINT = `${API_BASE_URL}/health`;

// 使用场景：聊天页提交用户消息后调用。
// 实现效果：把用户输入和 thread_id 包装成后端需要的请求体，发送到 POST /chat，并返回解析后的助手回复。
export async function sendChatRequest(
  message: string,
  threadId: string,
): Promise<ChatResponse> {
  const payload = buildChatRequestPayload(message, threadId);
  const response = await fetch(CHAT_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await buildHttpErrorMessage(response, "聊天请求失败"));
  }

  return (await response.json()) as ChatResponse;
}

// 使用场景：聊天页希望在助手回复生成过程中就逐步显示文本时调用。
// 实现效果：向后端 `POST /chat/stream` 发起请求，按 SSE 协议逐帧读取响应，并把增量内容交给回调函数。
//
// 传参方式：
// - `message`：传当前用户输入的纯文本。
// - `threadId`：传前端维护的会话 id，后端会把它当成 thread_id 使用。
// - `handlers`：传一个回调对象，按需实现 `onStart`、`onDelta`、`onDone`、`onError`。
//
// 参数对象包含的属性：
// - `handlers.onStart(chunk)`：收到第一帧 OpenAI 风格 chunk 时调用，参数里包含 id、model、choices 等元数据。
// - `handlers.onDelta(textChunk, chunk)`：收到正文增量时调用，`textChunk` 是本次新增文本。
// - `handlers.onDone()`：收到 `[DONE]` 结束标记时调用。
// - `handlers.onError(message)`：流已经开始但中途收到错误事件，或解析失败时调用。
//
// 返回结果：
// - 返回 `Promise<void>`。
// - Promise resolve 表示流正常结束；reject 表示流失败或被中断，上层通常会在 catch 中把错误显示到聊天记录里。
export async function streamChatRequest(
  message: string,
  threadId: string,
  handlers: StreamChatHandlers,
): Promise<void> {
  const payload = buildChatRequestPayload(message, threadId);
  // 这里不能用 EventSource，因为 EventSource 只支持 GET。
  // 当前后端要求的是 POST /chat/stream，并且请求体里还要带 message 和 thread_id，
  // 所以这里改用 fetch 发请求，再手动读取响应体流。
  const response = await fetch(CHAT_STREAM_ENDPOINT, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    throw new Error(await buildHttpErrorMessage(response, "流式聊天请求失败"));
  }

  // response.body 是浏览器提供的 ReadableStream。
  // getReader() 之后，我们就可以像“分批读取文件”一样，一块一块把 SSE 响应读出来。
  const reader = ensureReadableResponseBody(response).getReader();
  // TextDecoder 用来把 Uint8Array 字节块重新解码成字符串。
  // SSE 在网络层传的是字节，前端真正解析时需要先还原成文本。
  const decoder = new TextDecoder();
  // buffer 用来暂存“这一次读到了，但还没拼成完整 SSE 帧”的文本。
  // 因为网络分块位置不稳定，一帧 SSE 可能被拆成多次 reader.read() 才完整到达。
  const streamState: StreamRuntimeState = {
    buffer: "",
    // started 用来标记我们是否已经收到第一帧正常 chunk。
    // 这样上层只会在真正开始产出数据时触发一次 onStart。
    started: false,
    // doneReceived 用来确认后端有没有按约定发送最终的 [DONE] 标记。
    // 如果连接断了但没有 [DONE]，我们会把它视为“流被异常中断”。
    doneReceived: false,
  };

  try {
    while (true) {
      // 每次 read() 都会从网络流里取出下一小段数据。
      // 这里拿到的 value 不是一条完整消息，只是“当前已经到达浏览器的一段字节块”。
      const { value, done } = await reader.read();
      if (done) {
        // done=true 说明底层流已经结束，后面不会再有新字节进来了。
        break;
      }

      // 先把这次读到的字节解码成文本，再接到缓冲区尾部。
      // `stream: true` 表示 TextDecoder 还会继续等下一批字节，不要把内部解码状态提前清空。
      streamState.buffer += decoder.decode(value, { stream: true });
      processBufferedSseFrames(streamState, handlers);
    }

    // while 循环结束后，再做一次“收尾解码”。
    // 有些编码器会把最后一点还没吐出来的字符保留在内部缓冲区里，这一步是把它冲出来。
    streamState.buffer += decoder.decode();
    processBufferedSseFrames(streamState, handlers);
  } finally {
    // 不管成功还是失败，都要释放 reader。
    // 这样浏览器就知道这次流读取已经结束，不会继续占着底层资源。
    reader.releaseLock();
  }

  assertStreamCompleted(streamState, handlers);
}

// 使用场景：页面加载后、用户手动点击“刷新连接”时，或者定时检查后端存活状态时调用。
// 实现效果：请求 GET /health，确认当前配置的后端地址是否可访问，并返回后端摘要信息。
export async function fetchBackendHealth(): Promise<BackendHealthResponse> {
  const response = await fetch(HEALTH_ENDPOINT, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await buildHttpErrorMessage(response, "后端健康检查失败"));
  }

  return (await response.json()) as BackendHealthResponse;
}

// 使用场景：页面初始化侧边栏，或一轮聊天结束后需要刷新会话摘要列表时调用。
// 实现效果：请求后端会话列表接口，并直接返回适合侧边栏渲染的 conversations 数组。
export async function fetchChatSessions(): Promise<Conversation[]> {
  const response = await fetch(CHAT_SESSIONS_ENDPOINT, {
    method: "GET",
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await buildHttpErrorMessage(response, "会话列表加载失败"));
  }

  const data = (await response.json()) as ConversationListResponse;
  return data.conversations;
}

// 使用场景：页面根据 session id 恢复指定会话消息时调用。
// 实现效果：请求后端 transcript 接口，并返回该会话完整消息数组，供消息列表直接渲染。
export async function fetchChatSessionMessages(
  threadId: string,
): Promise<ChatMessage[]> {
  const response = await fetch(
    `${CHAT_SESSIONS_ENDPOINT}/${encodeURIComponent(threadId)}`,
    {
      method: "GET",
      cache: "no-store",
    },
  );

  if (!response.ok) {
    throw new Error(await buildHttpErrorMessage(response, "会话恢复失败"));
  }

  const data = (await response.json()) as SessionTranscriptResponse;
  return data.messages;
}

// 使用场景：聊天请求、健康检查或其他后端调用失败后调用。
// 实现效果：把浏览器原始错误转成更适合初学者理解的中文提示，帮助快速判断是“网络没通”还是“接口报错”。
export function formatBackendError(error: unknown): string {
  if (isNetworkError(error)) {
    return `无法连接到后端 ${API_BASE_URL}，请先启动 backend 服务。`;
  }

  if (error instanceof Error) {
    return error.message;
  }

  return "请求失败，原因未知。";
}

// 使用场景：同步聊天请求和流式聊天请求发送前都会调用。
// 实现效果：把页面上的参数整理成后端统一要求的请求体字段，减少不同请求函数各自拼接 JSON 的重复代码。
function buildChatRequestPayload(
  message: string,
  threadId: string,
): ChatRequestPayload {
  return {
    message,
    thread_id: threadId,
  };
}

type ParsedSseFrame = {
  eventName: string;
  data: string;
};

type StreamRuntimeState = {
  buffer: string;
  started: boolean;
  doneReceived: boolean;
};

// 使用场景：流式聊天接口已经返回 HTTP 200，但上层准备开始读取 `response.body` 时调用。
// 实现效果：确保响应体里真的带有可读的流对象；如果没有，就尽早抛出明确错误。
function ensureReadableResponseBody(response: Response) {
  if (!response.body) {
    throw new Error("后端没有返回可读取的流式响应。");
  }

  return response.body;
}

// 使用场景：浏览器每次读到新的 SSE 文本后调用。
// 实现效果：先标准化换行，再把已经完整的 SSE 帧逐个解析并交给事件处理函数，最后把剩余半帧文本留在 buffer 中。
//
// 传参方式：
// - `state`：传当前流式读取状态对象，里面至少要有 `buffer`、`started`、`doneReceived`。
// - `handlers`：传页面层提供的回调对象，用来接收开始、增量、结束和错误事件。
//
// 返回结果：
// - 这个函数本身不返回值。
// - 它会直接修改 `state.buffer`、`state.started` 和 `state.doneReceived`。
function processBufferedSseFrames(
  state: StreamRuntimeState,
  handlers: StreamChatHandlers,
) {
  // 统一换行符，避免 Windows / Linux / 代理层返回的换行格式不同，影响后面的 "\n\n" 分帧逻辑。
  state.buffer = normalizeSseBuffer(state.buffer);
  // 这里会把 buffer 里已经完整的 SSE 帧逐个取出来处理，
  // 没拼完整的那一小段会继续留在 buffer 里，等下一次 reader.read() 继续补齐。
  state.buffer = processCompleteSseFrames(state.buffer, (frame) => {
    const event = parseSseFrame(frame);
    if (!event) {
      return;
    }

    handleParsedSseEvent(event, state, handlers);
  });
}

// 使用场景：已经从一帧 SSE 文本里解析出 `eventName` 和 `data` 后调用。
// 实现效果：把协议层事件转换成前端真正关心的 `onStart / onDelta / onDone / onError` 回调。
//
// 传参方式：
// - `event`：传 `parseSseFrame(...)` 的返回值，里面已经包含标准化后的事件名和数据文本。
// - `state`：传当前流式运行状态，函数会在里面更新 `started` 和 `doneReceived`。
// - `handlers`：传页面层定义的事件回调。
//
// 返回结果：
// - 不返回值。
// - 遇到错误事件或坏数据时会直接抛错，让外层 `streamChatRequest(...)` 进入失败分支。
function handleParsedSseEvent(
  event: ParsedSseFrame,
  state: StreamRuntimeState,
  handlers: StreamChatHandlers,
) {
  if (event.eventName === "error") {
    // 这里处理的是“流已经建立成功，但后端中途主动发来一帧错误事件”的情况。
    // 这和前面 response.ok=false 不一样：前者是连流都没开始，后者是流中途失败。
    const detail = readStreamErrorMessage(event.data);
    handlers.onError?.(detail);
    throw new Error(detail);
  }

  if (event.data === "[DONE]") {
    // [DONE] 是我们仿 OpenAI 风格约定的结束标记。
    // 收到它就说明这次流已经正常完成，不需要再等新的正文 chunk。
    state.doneReceived = true;
    handlers.onDone?.();
    return;
  }

  // 走到这里，说明当前帧是一条正常的 OpenAI 风格 JSON chunk。
  const chunk = parseStreamChunk(event.data);
  if (!state.started) {
    state.started = true;
    handlers.onStart?.(chunk);
  }

  // 真正给聊天气泡追加内容的是 delta.content。
  // 有些 chunk 只包含 role 或 finish_reason，这时 extractDeltaContent 会返回空字符串。
  const textChunk = extractDeltaContent(chunk);
  if (textChunk) {
    handlers.onDelta?.(textChunk, chunk);
  }
}

// 使用场景：整个网络流已经结束，前端准备确认这次 SSE 是否算“正常完成”时调用。
// 实现效果：如果没有收到协议约定的 `[DONE]`，就把这次结束视为异常中断，并抛出错误给上层处理。
function assertStreamCompleted(
  state: StreamRuntimeState,
  handlers: StreamChatHandlers,
) {
  if (state.doneReceived) {
    return;
  }

  // 代码能走到这里，说明网络流虽然结束了，但我们没有收到协议约定的 [DONE]。
  // 这通常意味着后端中途断开、代理截断，或者某一段解析异常。
  const detail = "流式响应被提前中断。";
  handlers.onError?.(detail);
  throw new Error(detail);
}

// 使用场景：浏览器从 ReadableStream 读到一段原始文本后调用。
// 实现效果：统一把 `\r\n` 换成 `\n`，减少不同服务器或浏览器换行风格带来的解析差异。
function normalizeSseBuffer(buffer: string) {
  return buffer.replace(/\r\n/g, "\n");
}

// 使用场景：流式请求连续读到多段文本，需要从缓冲区里找出“已经完整的一帧 SSE 数据”时调用。
// 实现效果：逐个取出以空行结尾的完整帧交给回调处理，并返回尚未拼完整的剩余尾巴。
//
// 传参方式：
// - `buffer`：传当前累计的 SSE 原始文本缓冲区。
// - `onFrame`：传一个回调函数，每拿到一帧完整文本就调用一次。
//
// 返回结果：
// - 返回剩余的未完成缓冲区字符串。
// - 上层会把它保留到下一次 `reader.read()` 后继续拼接。
function processCompleteSseFrames(
  buffer: string,
  onFrame: (frame: string) => void,
) {
  let working = buffer;
  let boundaryIndex = working.indexOf("\n\n");

  while (boundaryIndex !== -1) {
    const frame = working.slice(0, boundaryIndex);
    working = working.slice(boundaryIndex + 2);
    if (frame.trim()) {
      onFrame(frame);
    }
    boundaryIndex = working.indexOf("\n\n");
  }

  return working;
}

// 使用场景：已经拿到一整帧 SSE 文本，需要提取 `event:` 和 `data:` 内容时调用。
// 实现效果：返回标准化后的事件名和 data 字符串；空帧或无 data 的帧返回 null。
function parseSseFrame(frame: string): ParsedSseFrame | null {
  let eventName = "message";
  const dataLines: string[] = [];

  for (const rawLine of frame.split("\n")) {
    const line = rawLine.trimEnd();
    if (!line) {
      continue;
    }

    if (line.startsWith("event:")) {
      eventName = line.slice("event:".length).trim();
      continue;
    }

    if (line.startsWith("data:")) {
      dataLines.push(line.slice("data:".length).trimStart());
    }
  }

  if (dataLines.length === 0) {
    return null;
  }

  return {
    eventName,
    data: dataLines.join("\n"),
  };
}

// 使用场景：解析到一帧普通 SSE data，且它不是 `[DONE]` 时调用。
// 实现效果：把 JSON 字符串解析成 OpenAI 风格的流式 chunk；格式不对时抛出更明确的中文错误。
function parseStreamChunk(data: string): ChatStreamChunk {
  try {
    return JSON.parse(data) as ChatStreamChunk;
  } catch {
    throw new Error("后端返回的流式数据格式不正确。");
  }
}

// 使用场景：已经拿到 OpenAI 风格 chunk，需要从中提取本次新增文本时调用。
// 实现效果：返回 `choices[0].delta.content`，如果这一帧只有 role 或 finish 标记，就返回空字符串。
function extractDeltaContent(chunk: ChatStreamChunk) {
  return chunk.choices[0]?.delta.content ?? "";
}

// 使用场景：收到 `event: error` 的 SSE 帧时调用。
// 实现效果：优先从 JSON 负载里提取 detail 字段；提取不到时退回原始文本，保证前端至少能显示可读错误。
function readStreamErrorMessage(data: string) {
  try {
    const payload = JSON.parse(data) as { detail?: unknown };
    if (typeof payload.detail === "string" && payload.detail.trim()) {
      return payload.detail;
    }
  } catch {
    // 错误事件也可能不是严格 JSON，这时就直接使用原始 data。
  }

  return data || "流式请求失败，原因未知。";
}

// 使用场景：后端返回了非 200 响应时调用。
// 实现效果：优先尝试读取后端返回的 detail 字段；如果读不到，再退回到更通用的 HTTP 状态码提示。
async function buildHttpErrorMessage(
  response: Response,
  fallback: string,
): Promise<string> {
  const detail = await readErrorDetail(response);
  return detail
    ? `${fallback}：${detail}`
    : `${fallback}（HTTP ${response.status}）`;
}

// 使用场景：buildHttpErrorMessage 想从后端错误响应里提取更具体的提示时调用。
// 实现效果：如果后端按 FastAPI 常见格式返回了 detail，就把它读出来；否则返回 null，让上层走兜底文案。
async function readErrorDetail(response: Response): Promise<string | null> {
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // 错误响应不一定是 JSON。
    // 例如代理层或网关报错时，返回的可能是一段纯文本。
    // 这里静默忽略解析失败，上层再回退到状态码提示即可。
  }

  return null;
}

// 使用场景：formatBackendError 想判断这次失败是不是“根本没连上服务器”时调用。
// 实现效果：把浏览器里最常见的网络连接异常识别出来，返回更明确的“请先启动后端”提示。
function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError;
}
