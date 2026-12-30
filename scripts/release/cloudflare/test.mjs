import test from "node:test";
import assert from "node:assert/strict";
import { check } from "./check.mjs";

const image = "registry.cloudflare.com/" + "0".repeat(32) + "/console-check@sha256:" + "a".repeat(64);
const env = { APPROVED_IMAGE: image, CHECK: { idFromName: (name) => name } };
const stdout = new TextEncoder().encode("console-local-2059-ok\n").buffer;

function fixture() {
  const events = [];
  const storage = {
    kv: new Map(),
    transactionSync: (fn) => fn(),
    async sync() { events.push(storage.kv.get("attempt").result); },
  };
  // The Durable Object synchronous KV interface uses put, not set.
  storage.kv.put = storage.kv.set.bind(storage.kv);
  const container = {
    images: { base: image }, running: false,
    start(options) {
      assert.equal(options.image, image);
      assert.equal(options.enableInternet, false);
      assert.equal(storage.kv.get("attempt").result, "held");
      events.push("start");
      this.running = true;
    },
    async setInactivityTimeout(ms) { assert.equal(ms, 90000); },
    async exec(argv) {
      assert.deepEqual(argv, ["/usr/local/bin/python", "-IB", "/app/scripts/release/cloudflare/check.py"]);
      events.push("exec");
      return { output: async () => ({ exitCode: 0, stdout }) };
    },
    async inspect() { return this.running ? { image } : null; },
    async destroy() { events.push("destroy"); this.running = false; },
  };
  return { container, storage, events, id: { equals: (name) => name === "console-2059-v1" } };
}

test("another instance cannot start with empty storage", async () => {
  const ctx = fixture();
  ctx.id.equals = () => false;
  await assert.rejects(check(ctx, env), /Wrong object/);
  assert.deepEqual(ctx.events, []);
});

test("concurrent requests and restart share one committed attempt", async () => {
  const ctx = fixture();
  const first = check(ctx, env);
  await assert.rejects(check(ctx, env));
  assert.deepEqual(await first, { image, result: "verified" });
  await assert.rejects(check({ ...fixture(), storage: ctx.storage }, env));
  assert.deepEqual(ctx.events, ["held", "start", "exec", "destroy", "verified"]);
});

test("no start on wrong image, active instance or failed persistence", async () => {
  const ctx = fixture();
  await assert.rejects(check(ctx, { ...env, APPROVED_IMAGE: image + "a" }));
  await assert.rejects(check(ctx, { ...env, APPROVED_IMAGE: "" }));
  ctx.container.running = true;
  await assert.rejects(check(ctx, env));
  ctx.container.running = false;
  ctx.storage.sync = async () => { throw new Error(); };
  await assert.rejects(check(ctx, env));
  assert.deepEqual(ctx.events, []);
});

for (const [name, override] of Object.entries({
  "lost reply": { exec: async () => { throw new Error(); } },
  "wrong actual image": { inspect: async () => ({ image: "other" }) },
  "bad result": { exec: async () => ({ output: async () => ({ exitCode: 1, stdout }) }) },
  "missing evidence": { exec: async () => ({ output: async () => ({ exitCode: 0, stdout: new ArrayBuffer(0) }) }) },
  "still running": { destroy: async () => {} },
})) {
  test(name, async () => {
    const ctx = fixture();
    Object.assign(ctx.container, override);
    await assert.rejects(check(ctx, env));
    assert.equal(ctx.storage.kv.get("attempt").result, "held");
    await assert.rejects(check({ ...fixture(), storage: ctx.storage }, env));
    if (name !== "still running") assert.equal(ctx.events.at(-1), "destroy");
  });
}
