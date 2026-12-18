import { afterEach, expect, it, vi } from "vitest";
import { CONNECTED_SYNC_MS, startSyncLoop, watchConsole } from "./push.js";
import { EVERY_MS } from "./service.js";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("wakes on reconnect or a local change and falls back to one-minute polling", async () => {
  vi.useFakeTimers();
  let local = "old";
  const run = vi.fn(async () => {});
  const loop = startSyncLoop(run, () => local);
  loop.connection(true);
  await vi.advanceTimersByTimeAsync(0);
  expect(run).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(EVERY_MS);
  expect(run).toHaveBeenCalledTimes(1);
  local = "new";
  await vi.advanceTimersByTimeAsync(1000);
  expect(run).toHaveBeenCalledTimes(2);
  await vi.advanceTimersByTimeAsync(CONNECTED_SYNC_MS);
  expect(run).toHaveBeenCalledTimes(3);
  loop.connection(false);
  await vi.advanceTimersByTimeAsync(0);
  expect(run).toHaveBeenCalledTimes(4);
  await vi.advanceTimersByTimeAsync(EVERY_MS);
  expect(run).toHaveBeenCalledTimes(5);
  await loop.stop();
  await vi.advanceTimersByTimeAsync(CONNECTED_SYNC_MS);
  expect(run).toHaveBeenCalledTimes(5);
});

it("coalesces notifications during a sync and then runs again without overlap", async () => {
  vi.useFakeTimers();
  let done: () => void;
  const first = new Promise<void>((resolve) => { done = resolve; });
  const run = vi.fn(async () => {});
  run.mockImplementationOnce(() => first);
  const loop = startSyncLoop(run, () => "");
  loop.request();
  loop.request();
  loop.request();
  expect(run).toHaveBeenCalledTimes(1);
  done!();
  await vi.advanceTimersByTimeAsync(0);
  expect(run).toHaveBeenCalledTimes(2);
  await loop.stop();
});

it("sends machine credentials only on its configured gateway socket and detects a dropped link", async () => {
  vi.useFakeTimers();
  const calls: { url: URL; headers: object }[] = [];
  const clients: Socket[] = [];
  class Socket extends EventTarget {
    readyState = 1;
    send = vi.fn();
    constructor(url: URL, options: { headers: object }) {
      super();
      calls.push({ url, headers: options.headers });
      clients.push(this);
    }
    close() {
      this.readyState = 3;
      this.dispatchEvent(new Event("close"));
    }
  }
  vi.stubGlobal("WebSocket", Socket);
  const update = vi.fn();
  const connection = vi.fn();
  const stop = watchConsole(
    () => ({ consoleUrl: "https://console.test", clientId: "example.access", clientSecret: "synthetic" }),
    update, connection,
  );
  expect(calls[0].url.href).toBe("wss://console.test/api/connector/events");
  expect(calls[0].headers).toEqual({ "CF-Access-Client-Id": "example.access", "CF-Access-Client-Secret": "synthetic" });
  clients[0].dispatchEvent(new Event("open"));
  clients[0].dispatchEvent(new MessageEvent("message", { data: "wanted" }));
  clients[0].dispatchEvent(new MessageEvent("message", { data: "reported" }));
  expect(update).toHaveBeenCalledTimes(1);
  expect(connection.mock.calls).toEqual([[true]]);
  await vi.advanceTimersByTimeAsync(37_000);
  expect(connection.mock.calls).toEqual([[true], [false]]);
  await vi.advanceTimersByTimeAsync(1600);
  expect(clients).toHaveLength(2);
  stop();
  await vi.advanceTimersByTimeAsync(EVERY_MS);
  expect(clients).toHaveLength(2);
});
