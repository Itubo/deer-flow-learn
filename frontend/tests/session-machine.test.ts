import assert from "node:assert/strict";
import { describe, test } from "node:test";

import {
  appendSessionMessage,
  getInitialSessionId,
  getHydrationSafeInitialSession,
  failRestoreSession,
  restoreSessionSuccess,
  shouldRestoreSelectedSession,
  startActiveSession,
  startDraftSession,
  startRestoreSession,
  type ChatMessage,
} from "../lib/session-machine";

// 这组测试只覆盖纯状态机函数，不依赖浏览器和 React。
// 这样可以快速确认：URL 初始化、恢复流程、新建会话、追加消息这些规则没有被改坏。
const message: ChatMessage = {
  id: "user-1",
  role: "user",
  content: "Hello",
  time: "09:30",
};

describe("session state machine", () => {
  test("uses idle as the hydration-safe first render state", () => {
    assert.deepEqual(getHydrationSafeInitialSession(), { status: "idle" });
  });

  test("starts idle when neither URL nor storage contains a session id", () => {
    assert.equal(getInitialSessionId("/", "", null), null);
  });

  test("prefers the /c path session id over the legacy query id", () => {
    assert.equal(
      getInitialSessionId("/c/path-id", "?session=query-id", "stored-id"),
      "path-id",
    );
  });

  test("keeps reading legacy query session ids", () => {
    assert.equal(
      getInitialSessionId("/", "?session=url-id", "stored-id"),
      "url-id",
    );
  });

  test("ignores local storage when the URL has no session id", () => {
    assert.equal(getInitialSessionId("/", "?q=search", "stored-id"), null);
  });

  test("decodes session ids from the /c path", () => {
    assert.equal(
      getInitialSessionId("/c/thread-%E6%B5%8B%E8%AF%95", "", null),
      "thread-测试",
    );
  });

  test("transitions through loading and active when restoring succeeds", () => {
    const loading = startRestoreSession("thread-1");
    assert.deepEqual(loading, { status: "loading", id: "thread-1" });

    assert.deepEqual(restoreSessionSuccess("thread-1", [message]), {
      status: "active",
      id: "thread-1",
      messages: [message],
    });
  });

  test("transitions to error when restoring fails", () => {
    assert.deepEqual(failRestoreSession("Session expired"), {
      status: "error",
      reason: "Session expired",
    });
  });

  test("creates active sessions without pre-populating messages", () => {
    assert.deepEqual(startActiveSession("thread-2"), {
      status: "active",
      id: "thread-2",
      messages: [],
    });
  });

  test("starts a new conversation draft in idle state", () => {
    assert.deepEqual(startDraftSession(), { status: "idle" });
  });

  test("appends messages only to active sessions", () => {
    const active = startActiveSession("thread-3");

    assert.deepEqual(appendSessionMessage(active, message), {
      status: "active",
      id: "thread-3",
      messages: [message],
    });
    assert.deepEqual(appendSessionMessage({ status: "idle" }, message), {
      status: "idle",
    });
  });

  test("does not restore the session that is already active or loading", () => {
    assert.equal(
      shouldRestoreSelectedSession(startActiveSession("thread-4"), "thread-4"),
      false,
    );
    assert.equal(
      shouldRestoreSelectedSession(startRestoreSession("thread-4"), "thread-4"),
      false,
    );
    assert.equal(
      shouldRestoreSelectedSession(startActiveSession("thread-4"), "thread-5"),
      true,
    );
  });
});
