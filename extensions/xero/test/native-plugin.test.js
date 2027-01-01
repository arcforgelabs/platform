import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { chmod, mkdir, mkdtemp, readdir, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import plugin from "../index.js";
import {
  connectionState,
  MAX_ATTACHMENT_DOWNLOAD_BYTES,
  childEnvironment,
  connectorRoot,
  readOauthContract,
  readStatus,
  redact,
  runEvidenceAttachments,
  runEvidenceAudit,
} from "../core.js";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function mockApi() {
  const gatewayMethods = [];
  const tools = [];
  const cliRegistrations = [];
  return {
    pluginConfig: {},
    gatewayMethods,
    tools,
    cliRegistrations,
    registerGatewayMethod(name, handler, options) {
      gatewayMethods.push({ name, handler, options });
    },
    registerTool(tool) {
      tools.push(tool);
    },
    registerCli(registrar, options) {
      cliRegistrations.push({ registrar, options });
    },
    services: [],
    registerService(service) {
      this.services.push(service);
    },
    httpRoutes: [],
    registerHttpRoute(params) {
      this.httpRoutes.push(params);
    },
  };
}

test("only the administrator can set up Xero and no agent tool handles sign-in", () => {
  const api = mockApi();
  plugin.register(api);
  assert.deepEqual(
    api.gatewayMethods.slice(1).map(({ name }) => name),
    ["xero.status", "xero.oauth.contract", "xero.connection", "xero.tenants.local"],
  );
  assert.equal(api.gatewayMethods[0].name, "xero.setup");
  assert.equal(api.gatewayMethods[0].options.scope, "operator.admin");
  assert.ok(api.gatewayMethods.slice(1).every(({ options }) => options.scope === "operator.read"));
  assert.deepEqual(api.tools.map(({ name }) => name), [
    "xero_status",
    "xero_changes",
    "xero_evidence_attachments",
    "xero_evidence_audit",
  ]);
  assert.equal(api.httpRoutes.length, 1);
  assert.equal(api.httpRoutes[0].path, "/xero/oauth/callback");
  assert.equal(api.httpRoutes[0].auth, "plugin");
  assert.equal(api.cliRegistrations.length, 1);
  assert.equal(api.cliRegistrations[0].options.descriptors[0].name, "xero");
  assert.deepEqual(api.services.map(({ id }) => id), []);
});

test("Gateway handler responds through the native RPC callback contract", async () => {
  const api = mockApi();
  plugin.register(api);
  const binding = api.gatewayMethods.find(({ name }) => name === "xero.oauth.contract");
  assert.ok(binding);
  const responses = [];
  await binding.handler({ params: {}, respond: (...args) => responses.push(args) });
  assert.equal(responses.length, 1);
  assert.equal(responses[0][0], true);
  assert.equal(responses[0][1].mode, "xero-openclaw-oauth-contract");
});

test("manifest exposes one native MCP server and no dashboard writes", async () => {
  const manifest = JSON.parse(await readFile(path.join(ROOT, "openclaw.plugin.json"), "utf8"));
  assert.deepEqual(manifest.contracts.tools, [
    "xero_status",
    "xero_changes",
    "xero_evidence_attachments",
    "xero_evidence_audit",
  ]);
  assert.deepEqual(Object.keys(manifest.mcpServers), ["xero"]);
  assert.equal(manifest.mcpServers.xero.transport, "stdio");
  assert.equal(manifest.mcpServers.xero.url, undefined);
  assert.equal(manifest.mcpServers.xero.command, "bash");
  assert.deepEqual(manifest.mcpServers.xero.args, ["./scripts/run-xero-mcp"]);
  // OpenClaw 9.8 has no separate list or call timeout: requestTimeoutMs covers
  // both, so it stays long for calls queued on the operation lock, and the
  // server answers tools/list from its cached catalogue. A wedged server
  // fails at initialize instead (connectionTimeoutMs, default 30 s).
  assert.ok(manifest.mcpServers.xero.connectionTimeoutMs <= 10000);
  assert.ok(manifest.mcpServers.xero.requestTimeoutMs > 120000);
  assert.equal(manifest.configSchema.properties.sharedServiceAutoStart.default, false);
  assert.equal(manifest.dashboard.dataBindings.length, 4);
  assert.deepEqual(manifest.dashboard.actionVerbs, []);
  assert.equal(manifest.configSchema.additionalProperties, false);
  assert.equal(manifest.configContracts, undefined);
});

test("evidence tools declare read-only tool policy now that they write no host files", async () => {
  const manifest = JSON.parse(await readFile(path.join(ROOT, "openclaw.plugin.json"), "utf8"));
  assert.deepEqual(Object.keys(manifest.toolMetadata), manifest.contracts.tools);
  for (const name of ["xero_changes", "xero_evidence_attachments", "xero_evidence_audit"]) {
    assert.deepEqual(manifest.toolMetadata[name], { replaySafe: true, sideEffecting: false, profiles: ["coding", "full"] });
  }
});

test("agent tool schemas accept no host path parameters", () => {
  const api = mockApi();
  plugin.register(api);
  for (const tool of api.tools) {
    const properties = Object.keys(tool.parameters.properties || {});
    assert.ok(!properties.some((name) => /path|^out$|^file$/.test(name)), `${tool.name}: ${properties}`);
    assert.equal(tool.parameters.additionalProperties, false);
  }
});

// Stand-in connector: records argv and emulates the CLI's download/audit output.
async function fakeConnector({ downloadBytes = 16, auditMissing = 3 } = {}) {
  const root = await mkdtemp(path.join(os.tmpdir(), "xero-plugin-test-"));
  await mkdir(path.join(root, "cli"));
  await writeFile(path.join(root, "attachment"), "A".repeat(downloadBytes));
  await writeFile(
    path.join(root, "download.json"),
    JSON.stringify({ ok: true, tenant_id: "t-1", filename: "supplier.pdf", out: "/private/out", content_type: "application/pdf" }),
  );
  const missing = Array.from({ length: auditMissing }, (_, index) => ({ object_id: `bill-${index + 1}` }));
  await writeFile(
    path.join(root, "audit.json"),
    JSON.stringify({ ok: true, mode: "evidence-audit", scanned_total: 9, missing_total: auditMissing, missing_current: missing, missing_frozen: [] }),
  );
  const script = [
    "#!/usr/bin/env bash",
    "set -euo pipefail",
    'root="$(cd "$(dirname "$0")/.." && pwd)"',
    'printf "%s\\n" "$@" > "$root/argv"',
    'if [ "$1 $2 $3" = "evidence attachments download" ]; then',
    '  cp "$root/attachment" "$8"',
    '  cat "$root/download.json"',
    'elif [ "$1 $2" = "evidence audit" ]; then',
    '  cat "$root/audit.json"',
    "fi",
    "",
  ].join("\n");
  const cli = path.join(root, "cli", "xero");
  await writeFile(cli, script);
  await chmod(cli, 0o755);
  return {
    config: { connectorRoot: root },
    argv: async () => (await readFile(path.join(root, "argv"), "utf8")).trim().split("\n"),
    cleanup: () => rm(root, { recursive: true, force: true }),
  };
}

async function attachmentTempDirs() {
  return (await readdir(os.tmpdir())).filter((name) => name.startsWith("arcforge-xero-attachment-"));
}

test("attachment download returns bounded base64 and removes its private temp file", async () => {
  const fake = await fakeConnector({ downloadBytes: 16 });
  const before = await attachmentTempDirs();
  try {
    const result = await runEvidenceAttachments(fake.config, {
      action: "download",
      kind: "bill",
      object_id: "inv-1",
      filename: "supplier.pdf",
    });
    assert.equal(result.ok, true);
    assert.equal(result.filename, "supplier.pdf");
    assert.equal(result.content_type, "application/pdf");
    assert.equal(result.byte_count, 16);
    assert.equal(result.encoding, "base64");
    assert.equal(Buffer.from(result.content_base64, "base64").toString(), "A".repeat(16));
    assert.equal(result.out, undefined);
    assert.ok(!JSON.stringify(result).includes(os.tmpdir()));
    const argv = await fake.argv();
    assert.ok(argv.indexOf("--out") > 0);
    assert.ok(argv[argv.indexOf("--out") + 1].startsWith(path.join(os.tmpdir(), "arcforge-xero-attachment-")));
    assert.deepEqual(await attachmentTempDirs(), before);
  } finally {
    await fake.cleanup();
  }
});

test("attachment download over the inline limit fails closed without content", async () => {
  const fake = await fakeConnector({ downloadBytes: MAX_ATTACHMENT_DOWNLOAD_BYTES + 1 });
  try {
    const result = await runEvidenceAttachments(fake.config, {
      action: "download",
      kind: "bill",
      object_id: "inv-1",
      filename: "huge.pdf",
    });
    assert.equal(result.ok, false);
    assert.equal(result.byte_count, MAX_ATTACHMENT_DOWNLOAD_BYTES + 1);
    assert.equal(result.content_base64, undefined);
    assert.match(result.error, /inline limit/);
  } finally {
    await fake.cleanup();
  }
});

test("evidence tools reject caller-supplied host paths before running the CLI", async () => {
  const fake = await fakeConnector();
  try {
    const download = await runEvidenceAttachments(fake.config, {
      action: "download",
      kind: "bill",
      object_id: "inv-1",
      filename: "supplier.pdf",
      out_path: "/etc/cron.d/owned",
    });
    const audit = await runEvidenceAudit(fake.config, { out_path: "/tmp/report.json" });
    assert.equal(download.ok, false);
    assert.equal(audit.ok, false);
    assert.match(download.error, /out_path is not accepted/);
    await assert.rejects(fake.argv());
  } finally {
    await fake.cleanup();
  }
});

test("evidence audit returns its report inline with bounded record lists", async () => {
  const fake = await fakeConnector({ auditMissing: 5 });
  try {
    const result = await runEvidenceAudit(fake.config, { kinds: ["bill"], max_records: 2 });
    assert.equal(result.ok, true);
    assert.deepEqual(await fake.argv(), ["evidence", "audit", "--kinds", "bill"]);
    const report = result.payload;
    assert.equal(report.missing_total, 5);
    assert.equal(report.missing_current_count, 5);
    assert.deepEqual(report.missing_current.map(({ object_id }) => object_id), ["bill-1", "bill-2"]);
    assert.equal(report.missing_frozen_count, 0);
    assert.equal(report.max_records, 2);
    assert.equal(report.truncated, true);
  } finally {
    await fake.cleanup();
  }
});

test("connector root resolves to the bundled connector by default", () => {
  assert.equal(connectorRoot(), path.join(ROOT, "connector"));
  assert.equal(connectorRoot({ connectorRoot: "/tmp/example-xero" }), "/tmp/example-xero");
});

test("child environment strips legacy static Xero secrets", () => {
  const env = childEnvironment({
    SAFE: "yes",
    ARC_FORGE_XERO_CLIENT_ID: "public-id",
    XERO_CLIENT_SECRET: "secret",
    XERO_CLIENT_BEARER_TOKEN: "token",
  });
  assert.equal(env.SAFE, "yes");
  assert.equal(env.ARC_FORGE_XERO_CLIENT_ID, "public-id");
  assert.equal(env.XERO_CLIENT_SECRET, undefined);
  assert.equal(env.XERO_CLIENT_BEARER_TOKEN, undefined);
});

test("redaction removes secret fields and URL/query credentials", () => {
  const value = redact({
    access_token: "secret-access",
    client_secret_required: false,
    nested: {
      authorization: "Bearer secret-token",
      url: "http://localhost/callback?code=one&session=two",
    },
  });
  assert.equal(value.access_token, "[redacted]");
  assert.equal(value.client_secret_required, false);
  assert.equal(value.nested.authorization, "[redacted]");
  assert.ok(!JSON.stringify(value).includes("secret-token"));
  assert.ok(!JSON.stringify(value).includes("code=one"));
  assert.ok(!JSON.stringify(value).includes("session=two"));
});

test("read-only Gateway status executes local diagnostics without network", async () => {
  const result = await readStatus({ commandTimeoutMs: 60000 });
  assert.equal(result.mode, "xero-openclaw-status");
  assert.equal(result.networkAccess, false);
  assert.equal(result.mutation, false);
  assert.deepEqual(Object.keys(result.checks), ["doctor", "auth", "rate", "lock", "mcp", "workflows"]);
  assert.ok(!JSON.stringify(result).match(/Bearer\s+(?!\[redacted\])/i));
});

test("OAuth binding reports exact local PKCE contract without a protected secret request", async () => {
  const result = await readOauthContract({ commandTimeoutMs: 60000 });
  assert.equal(result.mode, "xero-openclaw-oauth-contract");
  assert.equal(result.networkAccess, false);
  assert.equal(result.mutation, false);
  assert.deepEqual(result.protectedSecretFlow.staticSecretInputs, []);
  assert.equal(result.protectedSecretFlow.publicClientIdIsSecret, false);
  assert.equal(result.protectedSecretFlow.openclawSecretRequestRequired, false);
  const payload = result.contract.payload;
  assert.equal(payload.oauth_flow.pkce, true);
  assert.equal(payload.oauth_flow.local_cli_captures_callback_only, true);
  assert.equal(payload.xero_app.client_secret_required, false);
  assert.ok(payload.xero_app.scopes.includes("offline_access"));
});

test("every Xero manifest carries the one YYYY.M.PATCH release version", async () => {
  const read = async (file) => JSON.parse(await readFile(path.join(ROOT, file), "utf8")).version;
  const version = await read("package.json");
  assert.match(version, /^\d{4}\.(?:[1-9]|1[0-2])\.(?:0|[1-9]\d*)(?:-(?:beta\.)?[1-9]\d*)?$/);
  for (const file of ["openclaw.plugin.json", "plugin.json", ".codex-plugin/plugin.json", "package-lock.json"]) {
    assert.equal(await read(file), version, file);
  }
});

test("xero_changes checks its input before running the connector", async () => {
  const { runChanges } = await import("../core.js");
  assert.deepEqual(await runChanges({}, { kind: "journals" }), {
    ok: false,
    error: "kind must be one of invoices, bills, payments, contacts, credit-notes, bank-transactions.",
  });
  assert.equal((await runChanges({}, { kind: "invoices", page: 0 })).ok, false);
  assert.equal((await runChanges({}, { kind: "invoices", since: "yesterday" })).ok, false);
});

test("connection state maps auth status without token fields", () => {
  const status = (payload, ok = true) => connectionState({ ok, payload });
  assert.equal(connectionState(undefined), "unavailable");
  assert.equal(status({ ok: true }, false), "unavailable");
  assert.equal(status({ ok: false }), "needs-sign-in");
  assert.equal(status({ ok: true, identity_approved: false, tenant_count: 1 }), "needs-approval");
  assert.equal(status({ ok: true, identity_approved: true, tenant_count: 0 }), "no-organisation");
  assert.equal(status({ ok: true, identity_approved: true, tenant_count: 2 }), "choose-organisation");
  assert.equal(status({ ok: true, identity_approved: true, tenant_count: 1, active_tenant_id: "t" }), "ready");
});

test("callback closes the login tab without reflecting OAuth parameters", async (t) => {
  const api = mockApi();
  plugin.register(api);
  const directory = await mkdtemp(path.join(os.tmpdir(), "xero-return-"));
  const key = "ARC_FORGE_XERO_OAUTH_PENDING_DIR";
  const previous = process.env[key];
  t.after(async () => {
    if (previous === undefined) delete process.env[key];
    else process.env[key] = previous;
    await rm(directory, { recursive: true, force: true });
  });
  process.env[key] = directory;
  await writeFile(path.join(directory, "example123.expect"), "");
  const headers = {};
  let html;
  const res = { setHeader(k, v) { headers[k] = v; }, end(value) { html = value; } };
  await api.httpRoutes[0].handler({ method: "GET", url: "/xero/oauth/callback?state=example123&code=private123" }, res);
  assert.equal(res.statusCode, 200);
  assert.equal(headers["Cache-Control"], "no-store");
  assert.equal(headers["Referrer-Policy"], "no-referrer");
  assert.doesNotMatch(html, /example123|private123/);
  assert.match(html, /window\.close\(\)/);
  assert.match(html, /href="\/plugin\?plugin=arcforgelabs-xero&amp;id=connect"/);
  const nonce = html.match(/<script nonce="([^"]+)"/)[1];
  assert.ok(headers["Content-Security-Policy"].includes("script-src 'nonce-" + nonce + "'"));
  api.config = { gateway: { controlUi: { basePath: "/team%20ops/openclaw/" } } };
  await api.httpRoutes[0].handler({ method: "GET", url: "/xero/oauth/callback?state=example123&error=denied" }, res);
  assert.ok(html.includes('href="/team%20ops/openclaw/plugin?plugin=arcforgelabs-xero&amp;id=connect"'));
});

test("administrator setup starts one fixed worker and resumes a pending sign-in after reload", async () => {
  const { setupHandler } = await import("../setup.js");
  const { PassThrough } = await import("node:stream");
  const child = new EventEmitter();
  child.stdin = new PassThrough();
  child.stdout = new PassThrough();
  let launches = 0;
  const handle = setupHandler("/connector", {}, (command, args, options) => {
    assert.equal(command, "python3");
    assert.deepEqual(args, ["-E", path.join("/connector", "scripts", "xero_setup.py")]);
    assert.equal(options.stdio[2], "ignore");
    launches++;
    return child;
  });
  const call = (params) => new Promise((resolve) => {
    handle({ params, respond: (_, result) => resolve(result) });
  });
  const start = { action: "start", client: "a".repeat(32), email: "operator@example.test",
    redirect: "https://box.example.test/xero/oauth/callback", scope: "accounting.invoices" };
  assert.equal((await call({ ...start, redirect: "http://invalid" })).reason, "input");
  assert.equal((await call({ action: "upgrade", level: "admin", redirect: start.redirect })).reason, "input");
  const pending = call(start);
  assert.equal(JSON.parse(child.stdin.read()).scope, undefined);
  const url = "https://login.xero.com/identity/connect/authorize?state=test";
  child.stdout.write(JSON.stringify({ state: "waiting", editable: true, url, private: "ignored" }) + "\n");
  const waiting = await pending;
  assert.ok(waiting.editId);
  assert.deepEqual(waiting, { state: "waiting", url, editId: waiting.editId });
  assert.deepEqual(await call(start), { state: "waiting" });
  assert.deepEqual(await call({ action: "check" }), waiting);
  assert.deepEqual(await call({ action: "status" }), { state: "waiting" });
  assert.equal(launches, 1);
  child.stdout.write(JSON.stringify({ state: "processing" }) + "\n");
  assert.equal((await call({ action: "check" })).state, "busy");
  assert.equal((await call({ action: "edit", editId: waiting.editId })).state, "error");
  child.stdout.write(JSON.stringify({ state: "confirm", organisation: "Example", confirmation: "fresh" }) + "\n");
  assert.equal((await call({ action: "confirm", confirmation: "old" })).state, "error");
  assert.equal((await call({ action: "confirm", confirmation: "fresh" })).state, "busy");
  assert.equal(child.stdin.read().toString(), "fresh\n");
  child.stdout.write(JSON.stringify({ state: "ready", organisation: "Example", private: "ignored" }) + "\n");
  child.emit("close", 0);
  assert.deepEqual(await call({ action: "status" }), { state: "ready", organisation: "Example" });
});

test("the Xero setup page shows the exact callback and submits only operator inputs", async () => {
  const { default: ui } = await import("../dist/control-ui/xero-page.js");
  const manifest = JSON.parse(await readFile(path.join(ROOT, "openclaw.plugin.json")));
  assert.equal(manifest.id, ui.id);
  assert.equal(manifest.controlUi.entry, "dist/control-ui/xero-page.js");
  const nodes = [];
  const calls = [];
  let page, nav;
  const host = {
    ui: { registerPage(value) { page = value; }, registerNavigation(value) { nav = value; } },
    async request(method, data) {
      calls.push({ method, ...data });
      return data.action === "check" || data.action === "edit" ? { state: "empty" } :
        { state: "waiting", editId: "this-attempt", url: "https://login.xero.com/identity/connect/authorize?state=test" };
    },
  };
  ui.activate(host);
  assert.equal(page.id, nav.page.id);
  assert.equal(nav.icon, "coins");
  const documentBefore = globalThis.document, locationBefore = globalThis.location;
  globalThis.document = { createElement(tag) {
    const node = { tag, append() {}, remove() {}, replaceChildren() {}, setAttribute() {} };
    nodes.push(node);
    return node;
  } };
  globalThis.location = new URL("https://box.example.test/plugin");
  let view;
  try {
    view = page.mount({ replaceChildren() {} }, { host });
    await Promise.resolve();
    const callback = "https://box.example.test/xero/oauth/callback";
    assert.equal(nodes.find(n => n.tag === "code").textContent, callback);
    const [client, email] = nodes.filter(n => n.tag === "input");
    client.value = "B".repeat(32);
    email.value = "owner@example.test";
    nodes.find(n => n.tag === "form").onsubmit({ preventDefault() {} });
    await Promise.resolve();
    assert.deepEqual(calls[1], { method: "xero.setup", action: "start", client: client.value,
      email: email.value, redirect: callback, level: "basic", autoConnect: true });
    assert.ok(nodes.some(n => n.textContent === "Continue to Xero ↗"));
    await nodes.find(n => n.textContent === "Edit Client ID and email").onclick();
    assert.deepEqual(calls.at(-1), { method: "xero.setup", action: "edit", editId: "this-attempt" });
    host.request = async (_, data) => {
      calls.push(data);
      return { state: "ready", organisation: "Example", level: "basic" };
    };
    await nodes.find(n => n.textContent === "Check connection").onclick();
    nodes.find(n => n.textContent === "Manage permissions").onclick();
    assert.ok(client.disabled && email.disabled);
    for (const n of nodes.filter(n => n.type === "radio")) n.checked = n.value === "full";
    nodes.find(n => n.tag === "form").onsubmit({ preventDefault() {} });
    await Promise.resolve();
    assert.deepEqual(calls.at(-1), { action: "upgrade", redirect: callback, level: "full", autoConnect: true });
  } finally {
    view?.dispose();
    globalThis.document = documentBefore;
    globalThis.location = locationBefore;
  }
});

test("setup refuses to enrol against a separately managed service", async (t) => {
  t.mock.method(globalThis, "fetch", async () => ({ json: async () => ({ server: "xero" }) }));
  const api = mockApi();
  plugin.register(api);
  const binding = api.gatewayMethods.find(({ name }) => name === "xero.setup");
  const result = await new Promise(resolve => binding.handler({
    params: { action: "check" }, respond: (_, payload) => resolve(payload),
  }));
  assert.deepEqual(result, { state: "error", reason: "service" });
});

test("desktop opens only the configured HTTPS Xero page without starting OAuth", async () => {
  const { default: ui } = await import("../dist/control-ui/xero-page.js");
  const api = mockApi();
  const gateway = { controlUi: { basePath: "/team ops/" } };
  api.config = { gateway };
  plugin.register(api);
  const method = api.gatewayMethods.find(m => m.name === "xero.setup");
  let page;
  const calls = [];
  const host = {
    ui: { registerPage(value) { page = value; }, registerNavigation() {} },
    request(name, params) {
      calls.push([name, params]);
      return new Promise(resolve => method.handler({ params, respond: (_, data) => resolve(data) }));
    },
  };
  ui.activate(host);
  const documentBefore = globalThis.document, locationBefore = globalThis.location;
  const nodes = [];
  globalThis.document = { createElement(tag) {
    const node = { tag, append() {}, remove() {}, replaceChildren() {}, setAttribute() {} };
    nodes.push(node);
    return node;
  } };
  globalThis.location = new URL("tauri://localhost/plugin?private=desktop");
  try {
    for (const origin of [undefined, "http://box.test", "https://user@box.test", "https://box.test/?private=value", "https://box.test/"]) {
      nodes.length = 0;
      gateway.publicOrigin = origin;
      const view = page.mount({ replaceChildren() {} }, { host });
      await Promise.resolve();
      assert.deepEqual(calls.splice(0), [["xero.setup", { action: "browser" }]]);
      assert.equal(nodes.find(n => n.className === "af-badge").textContent, "Browser required");
      const link = nodes.find(n => n.textContent === "Open in browser");
      if (origin === "https://box.test/") {
        assert.equal(link.href, "https://box.test/team%20ops/plugin?plugin=arcforgelabs-xero&id=connect");
        assert.equal(link.target, "_blank");
        assert.equal(link.rel, "noopener noreferrer");
      } else {
        assert.equal(link, undefined);
        assert.match(nodes.find(n => n.className === "af-status").textContent, /HTTPS/);
      }
      view.dispose();
    }
  } finally {
    globalThis.document = documentBefore;
    globalThis.location = locationBefore;
  }
});

test("local desktop setup uses the exact loopback Gateway callback", async (t) => {
  const { default: ui } = await import("../dist/control-ui/xero-page.js");
  const callback = "http://localhost:18789/xero/oauth/callback";
  function handler(gateway) {
    const api = mockApi();
    api.config = { gateway };
    plugin.register(api);
    const method = api.gatewayMethods.find(m => m.name === "xero.setup");
    return params => new Promise(resolve => method.handler({ params, respond: (_, data) => resolve(data) }));
  }
  const local = { bind: "loopback", port: 18789 };
  const browser = { action: "browser" };
  for (const change of [{ bind: "lan" }, { tls: { enabled: true } }, { port: 0 }, { port: 65536 },
    { publicOrigin: "https://host.test" }]) {
    assert.equal((await handler({ ...local, ...change })(browser)).localCallback, null);
  }
  const rpc = handler(local);
  t.mock.method(globalThis, "fetch", async () => { throw Error("offline"); });
  const inputs = { action: "start", client: "A".repeat(32), email: "owner@example.test" };
  for (const redirect of [callback.replace("18789", "9999"), callback + "?extra", callback + "/"]) {
    assert.equal((await rpc({ ...inputs, redirect })).reason, "input");
  }
  assert.equal((await handler({ ...local, bind: "lan" })({ ...inputs, redirect: callback })).reason, "input");
  let page;
  const calls = [], nodes = [];
  const host = {
    ui: { registerPage(value) { page = value; }, registerNavigation() {} },
    request(name, params) {
      calls.push(params);
      return params.action === "browser" ? rpc(params) : Promise.resolve({ state: "empty" });
    },
  };
  ui.activate(host);
  const doc = globalThis.document, loc = globalThis.location;
  t.after(() => { globalThis.document = doc; globalThis.location = loc; });
  globalThis.document = { createElement(tag) {
    const node = { tag, append() {}, remove() {}, replaceChildren() {}, setAttribute() {} };
    nodes.push(node);
    return node;
  } };
  for (const origin of ["http://tauri.localhost", "tauri://localhost", "http://localhost:18789",
    "http://localhost:9999", "http://remote.test"]) {
    globalThis.location = new URL(origin);
    nodes.length = calls.length = 0;
    const view = page.mount({ replaceChildren() {} }, { host });
    await new Promise(resolve => setImmediate(resolve));
    if (origin.includes("9999") || origin.includes("remote")) {
      assert.deepEqual(calls, [browser]);
    } else {
      assert.deepEqual(calls, [browser, { action: "check", redirect: callback }]);
      assert.equal(nodes.find(n => n.tag === "code").textContent, callback);
      const [client, email] = nodes.filter(n => n.tag === "input");
      client.value = inputs.client;
      email.value = inputs.email;
      nodes.find(n => n.tag === "form").onsubmit({ preventDefault() {} });
      assert.deepEqual(calls.at(-1), { ...inputs, redirect: callback, level: "basic", autoConnect: true });
    }
    view.dispose();
  }
});

test("only the current pending first login can be edited", async () => {
  const { setupHandler } = await import("../setup.js");
  const { PassThrough } = await import("node:stream");
  const { EventEmitter } = await import("node:events");
  const child = Object.assign(new EventEmitter(), { stdin: new PassThrough(), stdout: new PassThrough() });
  const handle = setupHandler("/connector", {}, () => child);
  const call = params => new Promise(resolve => handle({ params, respond: (_, value) => resolve(value) }));
  const pending = call({ action: "start", client: "a".repeat(32), email: "owner@example.test",
    redirect: "https://example.test/xero/oauth/callback", autoConnect: true });
  child.stdin.read();
  child.stdout.write(JSON.stringify({ state: "waiting", editable: true,
    url: "https://login.xero.com/identity/connect/authorize?state=test" }) + "\n");
  const { editId } = await pending;
  assert.ok(editId);
  assert.equal((await call({ action: "check" })).editId, editId);
  assert.equal((await call({ action: "edit", editId: "old" })).state, "error");
  assert.equal(child.stdin.read(), null);
  assert.equal((await call({ action: "edit", editId })).state, "busy");
  assert.equal(child.stdin.read().toString(), "edit\n");
  child.stdout.write('{"state":"edited"}\n');
  child.emit("close");
  assert.deepEqual(await call({ action: "status" }), { state: "empty" });
  assert.equal((await call({ action: "edit", editId })).state, "error");
});

test("registration sends the full prompt once in a regular chat with default model and permissions", async t => {
  const { default: ui } = await import("../dist/control-ui/xero-page.js");
  let page, copied;
  const nodes = [], created = [], sent = [], opened = [];
  const callback = "http://localhost:18789/xero/oauth/callback";
  const host = {
    ui: { registerPage(value) { page = value; }, registerNavigation() {} },
    agents: { selectedId: "chosen", defaultId: "other" },
    sessions: {
      async create(values) { created.push(values); return "fresh"; },
      open(params) { opened.push(params); }
    },
    get dock() { throw Error("Setup must leave Home and the dock alone"); },
    async request(method, data) {
      if (method === "chat.send") { sent.push(data); return {}; }
      return data.action === "browser" ? { localCallback: callback } : { state: "empty" };
    }
  };
  for (const [obj, key, value] of [
    [globalThis, "location", new URL("tauri://localhost")],
    [globalThis, "document", { createElement(tag) {
      const node = { tag, append() {}, remove() {}, replaceChildren() {}, setAttribute() {}, select() {} };
      nodes.push(node);
      return node;
    } }],
    [globalThis, "navigator", { clipboard: { async writeText(text) { copied = text; } } }]
  ]) {
    const old = Object.getOwnPropertyDescriptor(obj, key);
    Object.defineProperty(obj, key, { configurable: true, value });
    t.after(() => old ? Object.defineProperty(obj, key, old) : delete obj[key]);
  }
  ui.activate(host);
  const view = page.mount({ replaceChildren() {} }, { host });
  t.after(() => view.dispose());
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(nodes.filter(n => n.tag === "details").length, 0);
  assert.deepEqual(nodes.filter(n => n.tag === "h2").map(n => n.textContent),
    ["1. Register your Xero app once", "2. Sign in to Xero"]);
  const [client, email] = nodes.filter(n => n.tag === "input");
  client.value = "F".repeat(32);
  email.value = "private@example.test";
  const ask = nodes.find(n => n.textContent === "Ask my agent");
  const copy = nodes.find(n => n.textContent === "Copy setup prompt");
  await copy.onclick();
  assert.equal(ask.hidden, false);
  assert.ok(copied.includes("Do not read or change financial records."));
  assert.ok(copied.includes(callback) && copied.includes("Ask User") && copied.includes("browser"));
  assert.ok(!copied.includes(client.value) && !copied.includes(email.value));
  assert.equal(sent.length, 0);
  await Promise.all([ask.onclick(), ask.onclick()]);
  await ask.onclick();
  assert.deepEqual(created, [{ agentId: "chosen" }]);
  assert.deepEqual(sent, [{ agentId: "chosen", sessionKey: "fresh", message: copied, idempotencyKey: "xero-setup:fresh" }]);
  assert.deepEqual(opened, [
    { agentId: "chosen", sessionKey: "fresh" },
    { agentId: "chosen", sessionKey: "fresh" }
  ]);
  navigator.clipboard.writeText = async () => { throw Error("denied"); };
  await copy.onclick();
  assert.equal(nodes.find(n => n.tag === "textarea").value, copied);
});
