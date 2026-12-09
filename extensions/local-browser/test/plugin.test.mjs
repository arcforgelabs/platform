import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import test from "node:test";

const hooks = registerHooks({
  resolve(specifier, context, nextResolve) {
    if (specifier === "openclaw/plugin-sdk/plugin-entry") {
      return { shortCircuit: true, url: "data:text/javascript,export const definePluginEntry=x=>x" };
    }
    if (specifier === "openclaw/plugin-sdk/gateway-method-runtime") {
      return {
        shortCircuit: true,
        url: "data:text/javascript,export const dispatchGatewayMethod=(method,chat)=>({ok:method==='chat.send',payload:{runId:chat.idempotencyKey}})",
      };
    }
    return nextResolve(specifier, context);
  },
});
const { default: plugin } = await import("../index.mjs");
hooks.deregister();

test("grants the admitted turn access to only its own desktop connection", async () => {
  const methods = new Map();
  let createTool;
  plugin.register({
    registerGatewayMethod: (name, handler) => methods.set(name, handler),
    registerTool: factory => { createTool = factory; },
  });
  const desktop = { connId: "desktop", connectionSignal: new AbortController().signal };
  const other = { ...desktop, connId: "other" };
  const sessionKey = "agent:main:desktop";
  const suppliedRunId = "fixture-run";
  let accepted;
  const tabId = "fixture-tab";
  const request = (method, params, client = desktop) =>
    methods.get("robo-local-browser." + method)({ params, client, respond(ok, payload) {
      assert.ok(ok);
      accepted = payload;
    } });
  await request("send", { chat: { sessionKey, idempotencyKey: suppliedRunId, message: "Use this tab" }, tabId });
  const runId = accepted.runId;
  assert.notEqual(runId, suppliedRunId);
  await request("send", { chat: { sessionKey, idempotencyKey: suppliedRunId, message: "Retry" }, tabId }, other);
  assert.equal(accepted.runId, runId);
  await assert.rejects(
    createTool({ runId: suppliedRunId, sessionKey }).execute("call", { kind: "inspect" }),
    /no local browser tab/,
  );
  await assert.rejects(request("poll", { runId }, other), /turn is closed/);
  await assert.rejects(
    createTool({ runId, sessionKey: "another-chat" }).execute("call", { kind: "inspect" }),
    /no local browser tab/,
  );
  const tool = createTool({ runId, sessionKey });
  for (const action of [{ kind: "inspect" }, { kind: "click", x: 7, y: 8 }, { kind: "type", text: "Test" }]) {
    const command = request("poll", { runId });
    const done = tool.execute("call", action);
    const received = await command;
    assert.deepEqual(received.action, action);
    assert.equal(received.tabId, tabId);
    assert.ok(received.deadline > Date.now());
    assert.throws(() => request("reply", { runId, id: "another-action", result: { ok: true } }), /no longer pending/);
    assert.throws(() => request("claim", { runId, id: received.id }, other), /turn is closed/);
    assert.ok(request("claim", { runId, id: received.id }).leaseMs > 0);
    request("reply", { runId, id: received.id, result: { ok: true, page: { title: "Test" } } });
    assert.ok((await done).content[0].text);
  }
  const cancelled = new AbortController();
  const command = request("poll", { runId });
  const done = tool.execute("call", { kind: "click", x: 7, y: 8 }, cancelled.signal);
  const action = await command;
  cancelled.abort();
  await assert.rejects(done, /cancelled/);
  assert.throws(() => request("claim", { runId, id: action.id }), /no longer pending/);
  request("close", { runId });
  await assert.rejects(tool.execute("call", { kind: "inspect" }), /no local browser tab/);
});
