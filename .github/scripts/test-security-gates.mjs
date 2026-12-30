// Run in the isolated staging directory against the exact pinned upstream.
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const { publishGuardStatus } = await import(pathToFileURL(resolve("scripts/github/guard-shared.mjs")));
const old = "platform/ci-gate";
const gate = "platform/security-gate";
const sha = "a".repeat(40);
const writes = [];
let reject = "";
const history = [{ context: old, creator: { login: "github-actions[bot]", type: "Bot" },
  description: "PR #42: Scheduled" }];
const guard = {
  context: old, owner: "owner", repo: "repo", runUrl: "https://example.org/run/1",
  pullRequest: { number: 42, head: { sha }, base: { ref: "main" } },
  api: {
    async paginate() { return history; },
    async request(path, options) {
      assert.equal(path, "/repos/owner/repo/statuses/" + sha);
      assert.equal(options.method, "POST");
      const body = JSON.parse(options.body);
      assert.equal(body.target_url, guard.runUrl);
      writes.push([body.context, body.state]);
      if (body.context === reject) throw new Error("publication refused");
    },
  },
};
for (const state of ["pending", "failure", "success"]) {
  await publishGuardStatus(guard, state, "verdict");
  assert.deepEqual(writes.splice(0), (state === "success" ? [gate, old] : [old, gate]).map(c => [c, state]));
}
await publishGuardStatus({ ...guard, context: "platform/dependency-review" }, "pending", "waiting");
assert.deepEqual(writes.splice(0), [["platform/dependency-review", "pending"]]);
reject = gate;
await assert.rejects(publishGuardStatus(guard, "success", "passed"), /publication refused/);
assert.deepEqual(writes.splice(0), [[gate, "success"]]);
reject = old;
await assert.rejects(publishGuardStatus(guard, "failure", "failed"), /publication refused/);
assert.deepEqual(writes.splice(0), [[old, "failure"], [gate, "failure"]]);
reject = "";
history.push(...Array.from({ length: 900 }, () => ({ context: gate })));
await assert.rejects(publishGuardStatus(guard, "success", "passed"), /capacity/);
assert.deepEqual(writes.splice(0), [[gate, "failure"]]);
