import assert from "node:assert/strict";
import { createCipheriv, createPublicKey, publicEncrypt, randomBytes } from "node:crypto";
import { appendFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const { SLOT_ID: slot, OPERATION: op, PUBLIC_KEY: key } = process.env;
const labels = ["self-hosted", "linux", "x64", "platform-workstation"];
const group = "/runner-groups/16";
const name = "platform-slot-" + slot;

async function api(path, method = "GET", data) {
  const res = await fetch("https://api.github.com/orgs/arcforgelabs/actions" + path, {
    method,
    redirect: "error",
    headers: {
      authorization: "Bearer " + process.env.RUNNER_APP_TOKEN,
      accept: "application/vnd.github+json",
      "x-github-api-version": "2026-03-10",
      "content-type": "application/json",
    },
    body: data && JSON.stringify(data),
  });
  if (!res.ok) throw Error("Runner API status " + res.status + " for " + path);
  if (res.status !== 204) return res.json();
}

// The organization inventory does not reliably expose ephemeral. Require
// proof of issuance by generate-jitconfig for this exact numeric runner ID.
// Artifact names alone are untrusted. Check the producing run too.
async function verifyIssuance(id, issuedSlot) {
  const root = "https://api.github.com/repos/arcforgelabs/platform/actions";
  async function read(path) {
    const res = await fetch(root + path, {
      redirect: "error",
      headers: { authorization: "Bearer " + process.env.RUN_METADATA_TOKEN },
    });
    assert(res.ok);
    return res.json();
  }
  const artifactName = `sealed-registration-${issuedSlot}-${id}`;
  const list = await read("/artifacts?name=" + artifactName);
  assert(list.total_count === 1 && list.artifacts.length === 1);
  const artifact = list.artifacts[0];
  assert(artifact.name === artifactName && artifact.expired === false);
  const runId = artifact.workflow_run.id;
  assert(Number.isSafeInteger(runId) && runId > 0);
  const run = await read("/runs/" + runId);
  assert(run.id === runId && run.conclusion === "success" && run.run_attempt === 1);
  assert(run.actor.id === 7961255 && run.event === "workflow_dispatch");
  assert(run.workflow_id === 470280943);
  // Intentionally fail closed across merges. Restart the slot on the new main
  // so issuance and admission always use the exact same trusted code.
  assert(run.head_branch === "main" && run.head_sha === process.env.GITHUB_SHA);
  assert(run.display_title === "Workstation register " + issuedSlot);
}

async function run() {
  assert.match(slot, /^[0-9a-f]{32}$/);
  if (op === "create-security-group") {
    assert(!key && process.env.GITHUB_REPOSITORY_ID === "1409878220");
    const { createSecurityGroup } = await import("./security-group.mjs");
    return createSecurityGroup(api);
  }
  const g = await api(group);
  assert(g.name === "platform-workstation-ci" && g.default === false && g.inherited === false);
  assert(g.visibility === "selected" && g.allows_public_repositories === false);
  assert(g.restricted_to_workflows === true);
  assert.deepEqual(g.selected_workflows, ["arcforgelabs/platform/.github/workflows/ci.yml@refs/heads/main"]);
  const repos = await api(group + "/repositories");
  assert(repos.total_count === 1 && repos.repositories[0].id === 1409878220);
  assert(repos.repositories[0].private === true);
  const list = await api(group + "/runners");
  // The workflow concurrency group serializes admission. Only the initial
  // slot may enable local mode. Replacements can coexist with known JITs.
  assert(list.total_count === list.runners.length && list.total_count <= 8);
  if (op === "check") {
    assert(list.total_count === 0);
    return;
  }
  if (op === "register") {
    assert(list.total_count < 8);
    const seen = new Set([name]);
    for (const peer of list.runners) {
      const match = /^platform-slot-([0-9a-f]{32})$/.exec(peer.name);
      assert(match && !seen.has(peer.name));
      seen.add(peer.name);
      assert(Number.isSafeInteger(peer.id) && peer.id > 0);
      assert.deepEqual(peer.labels.map(l => l.name.toLowerCase()).sort(), [...labels].sort());
      await verifyIssuance(peer.id, match[1]);
    }
    const publicKey = createPublicKey({ key: Buffer.from(key, "base64"), format: "der", type: "spki" });
    assert(publicKey.asymmetricKeyType === "rsa" && publicKey.asymmetricKeyDetails.modulusLength === 3072);
    const secret = randomBytes(32);
    const wrapped = publicEncrypt({ key: publicKey, oaepHash: "sha256" }, secret);
    const iv = randomBytes(12);
    const cipher = createCipheriv("aes-256-gcm", secret, iv);
    const result = await api("/runners/generate-jitconfig", "POST", {
      name, labels, runner_group_id: 16, work_folder: "_work",
    });
    const id = result.runner.id;
    assert(Number.isSafeInteger(id) && id > 0 && result.runner.name === name);
    appendFileSync(process.env.GITHUB_OUTPUT, `artifact=sealed-registration-${slot}-${id}\n`);
    const ciphertext = Buffer.concat([cipher.update(result.encoded_jit_config, "utf8"), cipher.final()]);
    const packet = [wrapped, iv, ciphertext, cipher.getAuthTag()].map(b => b.toString("base64"));
    writeFileSync(join(process.env.RUNNER_TEMP, "registration.json"), JSON.stringify(packet),
      { mode: 0o600, flag: "wx" });
    return;
  }
  const matches = list.runners.filter(r => r.name === name);
  if (op === "remove" && matches.length === 0) return;
  assert(matches.length === 1 && (op === "remove" || list.total_count === 1));
  const entry = matches[0];
  assert(Number.isSafeInteger(entry.id) && entry.id > 0 && entry.name === name);
  // Read the individual runner as well as the group inventory. Never log the
  // API payload, registration, host name or arbitrary label text.
  const r = await api("/runners/" + entry.id);
  assert(r.id === entry.id && r.name === name);
  const actual = new Set(r.labels.map(l => l.name.toLowerCase()));
  const exact = actual.size === labels.length && labels.every(label => actual.has(label));
  const state = ["online", "offline"].includes(r.status) ? r.status : "unknown";

  console.log("Runner", r.id, state, "idle", r.busy === false, "labels match", exact);
  assert(r.busy === false && entry.busy !== true && exact);
  if (op === "ready") {
    assert(r.status === "online" && entry.status === "online" && entry.busy === false);
    await verifyIssuance(r.id, slot);
    console.log("Verified single-job issuance for runner", r.id);
    return;
  }
  // A never-connected registration can be missing its runtime metadata.
  // Only the exact random slot in this dedicated group can be discarded.
  assert(op === "remove" && r.status === "offline" && entry.status === "offline");
  await api("/runners/" + r.id, "DELETE");
  const after = await api(group + "/runners");
  assert(after.total_count === after.runners.length);
  assert(!after.runners.some(peer => peer.id === r.id || peer.name === name));
}

run().catch(err => {
  console.error(err.message.startsWith("Runner API status ") ? err.message : "Workstation admission failed");
  process.exitCode = 1;
});
