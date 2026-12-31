import test from "node:test";
import assert from "node:assert/strict";
import { check } from "./check.mjs";

const image = "registry.cloudflare.com/" + "0".repeat(32) + "/console-check@sha256:" + "a".repeat(64);
const env = { CHECK_ID: "a".repeat(32), START_BEFORE: String(Math.floor(Date.now()/1000)+600), APPROVED_IMAGE: image, CHECK: { idFromName: (name) => name } };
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
  assert.deepEqual(await first, { id: env.CHECK_ID, image, result: "verified" });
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

import { invoke } from "./caller.mjs";

function controller() {
  const calls = [];
  const id = "a".repeat(32);
  const actor = {
    async run() { calls.push("run"); return { id, result: "verified", image }; },
    async status() { calls.push("status"); return { attempt: { id, result: "verified", image }, stopped: true }; },
  };
  const config = {
    ...env, CHECK_ID: id, START_BEFORE: String(Math.floor(Date.now() / 1000) + 60),
    CHECK: { getByName(name) { assert.equal(name, "console-2059-v1"); return actor; } },
  };
  const step = {
    do(name, opts, op) {
      assert.equal(opts.retries.limit, 0);
      return op();
    },
  };
  return { calls, config, actor, start: (verb) => invoke(config, { instanceId: verb + "-" + id }, step) };
}

test("one fixed workflow operation with separate readback", async () => {
  const { start, calls } = controller();
  assert.equal((await start("run")).verified, true);
  assert.deepEqual(calls, ["run", "status"]);
});

test("invalid ID, missing approval, expired or excessive window cannot start", async () => {
  const { start, calls, config } = controller();
  await assert.rejects(start("unexpected"));
  for (const cutoff of ["", "1000000000", "9999999999"]) {
    config.START_BEFORE = cutoff;
    await assert.rejects(start("run"));
  }
  config.CHECK_ID = "";
  await assert.rejects(start("run"));
  assert.deepEqual(calls, []);
});

test("post-expiry status never starts, stale evidence fails", async () => {
  const { start, calls, config } = controller();
  config.START_BEFORE = "";
  config.APPROVED_IMAGE = "other";
  assert.equal((await start("status")).verified, false);
  assert.deepEqual(calls, ["status"]);
});

test("another check on the same image cannot report verified", async () => {
  const { start, actor } = controller();
  actor.status = async () => ({ stopped: true, attempt: { id: "b".repeat(32), result: "verified", image } });
  assert.equal((await start("status")).verified, false);
});

test("no direct invocation with missing ID or timeout during commit", async () => {
  const ctx = fixture();
  await assert.rejects(check(ctx, { ...env, CHECK_ID: "" }));
  const scoped = { ...env };
  ctx.storage.sync = async () => { scoped.START_BEFORE = "1000000000"; };
  await assert.rejects(check(ctx, scoped));
  assert.equal(ctx.storage.kv.get("attempt").result, "held");
  assert.equal(ctx.events.includes("start"), false);
});
