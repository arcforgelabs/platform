import { EVERY_MS } from "./service.js";

export const CONNECTED_SYNC_MS = 2 * EVERY_MS;
const OBSERVE_MS = 1000;
type Timer = ReturnType<typeof setTimeout>;

export function startSyncLoop(run: () => Promise<void>, observe: () => string) {
  let connected = false;
  let stopping = false;
  let queued = false;
  let pending: Promise<void> | undefined;
  let timer: Timer | undefined;
  let last = observe();

  function schedule(ms: number) {
    clearTimeout(timer);
    timer = setTimeout(request, ms);
    timer.unref?.();
  }

  function request() {
    if (stopping) return;
    if (pending) {
      queued = true;
      return;
    }
    clearTimeout(timer);
    pending = run().finally(() => {
      pending = undefined;
      const again = queued;
      queued = false;
      if (!stopping) schedule(again ? 0 : connected ? CONNECTED_SYNC_MS : EVERY_MS);
    });
  }

  const sampler = setInterval(() => {
    if (!connected) return;
    const value = observe();
    if (value !== last) {
      last = value;
      request();
    }
  }, OBSERVE_MS);
  sampler.unref?.();
  schedule(5000);

  return {
    request,
    connection(active: boolean) {
      if (stopping || active === connected) return;
      connected = active;
      last = observe();
      // Read the authoritative revision on reconnect. A disconnect can also
      // hide a final signal, so fall back immediately before normal polling.
      request();
    },
    async stop() {
      stopping = true;
      clearTimeout(timer);
      clearInterval(sampler);
      await pending;
    },
  };
}

type Connection = { consoleUrl: string; clientId: string; clientSecret: string };
type SocketConstructor = new (url: URL, options: { headers: Record<string, string> }) => WebSocket;

export function watchConsole(
  connect: () => Connection | undefined,
  update: () => void,
  connection: (active: boolean) => void,
) {
  // Node's WebSocket accepts Undici's headers option. The browser WebSocket
  // used by Console does not send machine credentials.
  const Socket = globalThis.WebSocket as unknown as SocketConstructor | undefined;
  if (!Socket) return () => {};
  let stopped = false;
  let socket: WebSocket | undefined;
  let retry: Timer | undefined;
  let timeout: Timer | undefined;
  let heartbeat: ReturnType<typeof setInterval> | undefined;
  let backoff = 1000;

  function clearLink() {
    clearTimeout(timeout);
    clearInterval(heartbeat);
  }

  function reconnect() {
    if (stopped) return;
    retry = setTimeout(open, backoff + Math.floor(Math.random() * 500));
    retry.unref?.();
    backoff = Math.min(backoff * 2, 60_000);
  }

  function open() {
    const cfg = connect();
    if (!cfg) return reconnect();
    let ws: WebSocket;
    try {
      const url = new URL("/api/connector/events", cfg.consoleUrl);
      if (url.protocol !== "https:") return;
      url.protocol = "wss:";
      ws = new Socket!(url, { headers: {
        "CF-Access-Client-Id": cfg.clientId,
        "CF-Access-Client-Secret": cfg.clientSecret,
      } });
    } catch {
      reconnect();
      return;
    }
    socket = ws;
    let active = false;
    const disconnect = () => {
      if (!active) return;
      active = false;
      if (!stopped) connection(false);
    };
    const close = () => {
      disconnect();
      ws.close();
    };
    timeout = setTimeout(close, 15_000);
    timeout.unref?.();
    ws.addEventListener("open", () => {
      if (stopped) return close();
      clearTimeout(timeout);
      backoff = 1000;
      active = true;
      connection(true);
      heartbeat = setInterval(() => {
        if (ws.readyState !== 1) return;
        ws.send("ping");
        timeout = setTimeout(close, 12_000);
        timeout.unref?.();
      }, 25_000);
      heartbeat.unref?.();
    });
    ws.addEventListener("message", (event) => {
      if (stopped) return;
      if (event.data === "pong") clearTimeout(timeout);
      if (event.data === "wanted" || event.data === "setup") update();
    });
    ws.addEventListener("error", close);
    ws.addEventListener("close", () => {
      clearLink();
      socket = undefined;
      disconnect();
      if (stopped) return;
      reconnect();
    }, { once: true });
  }

  open();
  return () => {
    stopped = true;
    clearTimeout(retry);
    clearLink();
    socket?.close();
  };
}
