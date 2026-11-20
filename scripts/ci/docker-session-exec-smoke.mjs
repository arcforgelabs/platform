// Non-gating smoke test. Copy into scripts/ in the pinned OpenClaw checkout. Run only on a disposable Linux Docker runner.
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { createHash, randomUUID } from "node:crypto";
import fs from "node:fs/promises";
import net from "node:net";
import { createServer } from "node:http";
import os from "node:os";
import path from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { promisify } from "node:util";
import { applyMockOpenAiModelConfig } from "./e2e/lib/fixtures/mock-openai-config.mjs";
import { readBody, writeJson } from "./e2e/lib/mock-openai-http.mjs";
import { runManagedCommand } from "./lib/managed-child-process.mts";

const cwd = path.resolve(import.meta.dirname, "..");
const image = process.argv[3];
const selfTest = process.argv[2] === "--test-mock-handshake";
assert(
  selfTest || (process.platform === "linux" && process.argv[2] === "--disposable-docker" && image),
  "Usage on a disposable Linux runner: node scripts/docker-session-exec-smoke.mjs --disposable-docker IMAGE",
);
if (!selfTest) {
  await fs.access(path.join(cwd, "dist/index.js"));
}
const WebSocket = selfTest ? undefined : (await import("ws")).default;
const run = promisify(execFile);
const root = await fs.realpath(await fs.mkdtemp(path.join(os.tmpdir(), "openclaw-docker-smoke-")));
const state = path.join(root, "state");
const workspace = path.join(root, "workspace");
const configPath = path.join(state, "openclaw.json");
const mockScript = path.join(root, "mock.json");
const role = "smoke_member";
const user = "sandbox-smoke@example.test";
const origin = "https://localhost";
const nonce = randomUUID();
const key = `agent:main:dashboard:docker-smoke-${nonce}`;
const runId = randomUUID();
const callId = "call_docker_smoke";
const toolArgs = { command: "/usr/bin/true" };
const marker = "DOCKER_SMOKE_TURN_DONE";
const scopes = ["operator.read", "operator.write", "operator.sessions.write"];
// Do not inherit credentials, proxy settings, or a named Docker context.
const env = {
  PATH: process.env.PATH,
  HOME: root,
  XDG_CONFIG_HOME: path.join(root, "xdg-config"),
  XDG_STATE_HOME: path.join(root, "xdg-state"),
  XDG_CACHE_HOME: path.join(root, "xdg-cache"),
  DOCKER_HOST: "unix:///var/run/docker.sock",
  OPENAI_API_KEY: "synthetic-fixture",
  OPENCLAW_HOME: root,
  OPENCLAW_STATE_DIR: state,
  OPENCLAW_CONFIG_PATH: configPath,
  OPENCLAW_NO_RESPAWN: "1",
  OPENCLAW_SKIP_CHANNELS: "1",
  OPENCLAW_SKIP_STARTUP_MODEL_PREWARM: "1",
  OPENCLAW_DISABLE_UPDATE_CHECK: "1",
};
const docker = async (...args) =>
  (await run("docker", args, { env, timeout: 30_000 })).stdout.trim();
// Keep the prefix within the space left by the Docker sandbox name allocator.
const containerPrefix = `ocs-${nonce.replaceAll("-", "").slice(0, 12)}-`;
const containerFilter = `name=^/${containerPrefix}`;
const scopeHash = (text) => createHash("sha256").update(text).digest("hex").slice(0, 32);
const children = [];
const cancellation = new AbortController();
let socket;
let mockGate;
let executionWindow;
let mockFacts;
let matchingResult = false;
let dockerReady = false;
let proof;
let stage = "Docker and prebuilt image preflight";

async function freePort() {
  return await new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close((error) => (error ? reject(error) : resolve(port)));
    });
  });
}

// Keep the upstream scripted mock, but do not let its positional script
// advance unless the live request proves the expected tool handoff.
async function startMockGate(upstreamPort) {
  let offered = false;
  const server = createServer(async (req, res) => {
    try {
      if (req.method !== "POST" || req.url !== "/v1/responses") {
        writeJson(res, 404, { error: { message: "Unexpected mock route" } });
        return;
      }
      const raw = await readBody(req);
      const body = JSON.parse(raw);
      const outputs = Array.isArray(body?.input)
        ? body.input.filter((entry) => entry?.type === "function_call_output")
        : [];
      const declaresExec = Array.isArray(body?.tools) &&
        body.tools.some((tool) => tool?.type === "function" && tool.name === "exec");
      const matches = outputs.some(
        (output) =>
          output.call_id === callId &&
          (typeof output.output === "string" || Array.isArray(output.output)),
      );
      mockFacts = { offered, declaresExec, toolOutputs: outputs.length, matches };
      if (matchingResult || (offered ? !matches : !declaresExec || outputs.length !== 0)) {
        writeJson(res, 422, { error: { message: "Unexpected Docker smoke tool handshake" } });
        return;
      }
      matchingResult = offered;
      offered = true;
      const upstream = await fetch("http://127.0.0.1:" + upstreamPort + "/v1/responses", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: raw,
        signal: AbortSignal.timeout(5_000),
      });
      const payload = Buffer.from(await upstream.arrayBuffer());
      res.writeHead(upstream.status, { "content-type": upstream.headers.get("content-type") });
      res.end(payload);
    } catch {
      writeJson(res, 502, { error: { message: "Docker smoke mock request failed" } });
    }
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  return server;
}

async function readDockerEvents({ since, scope }) {
  const output = await docker(
    "events", "--since", since, "--until", new Date().toISOString(),
    "--filter", "type=container", "--filter", "label=openclaw.sessionKey=" + scope,
    "--format", "{{json .}}",
  );
  return output.split("\n").filter(Boolean).map(JSON.parse);
}

const smokeCommandStart = /^exec_start: \/bin\/sh -lc .*; \/usr\/bin\/true$/u;
const safeDockerId = (value) => /^[0-9a-f]{64}$/u.test(value ?? "") ? value : undefined;

async function reportFailureEvidence() {
  if (mockFacts) {
    console.error("Mock handshake facts: " + JSON.stringify(mockFacts));
  }
  if (!executionWindow) {
    return;
  }
  try {
    const events = await readDockerEvents(executionWindow);
    const execEvents = events.filter(({ Action }) => /^exec_(?:create|start|die)\b/u.test(Action));
    const summary = execEvents.slice(-8).map(({ Action, Actor }) => ({
      action: Action.split(":")[0],
      smokeCommand: smokeCommandStart.test(Action),
      containerId: safeDockerId(Actor.ID),
      execId: safeDockerId(Actor.Attributes.execID),
      exitCode: /^\d{1,3}$/u.test(Actor.Attributes.exitCode ?? "")
        ? Number(Actor.Attributes.exitCode)
        : undefined,
    }));
    console.error("Scoped Docker evidence: " + JSON.stringify({
      scope: executionWindow.scope,
      eventCount: events.length,
      execEventCount: execEvents.length,
      events: summary,
    }));
  } catch {
    console.error("Scoped Docker evidence unavailable before cleanup");
  }
}

function start(label, args, childEnv) {
  const stop = new AbortController();
  let outcome;
  let startupOutput = "";
  let capturingStartup = true;
  const captureStartup = (chunk) => {
    if (capturingStartup) {
      startupOutput = (startupOutput + chunk).slice(-8_192);
    }
  };
  const completion = runManagedCommand({
    bin: process.execPath,
    args,
    cwd,
    env: childEnv,
    shell: false,
    stdio: ["ignore", "pipe", "pipe"],
    onReady(child) {
      child.stdout.on("data", captureStartup);
      child.stderr.on("data", captureStartup);
    },
    signal: AbortSignal.any([stop.signal, cancellation.signal]),
    onSignal: () => cancellation.abort(new Error("Interrupted")),
    abortKillGraceMs: 2_000,
    cleanupDrainTimeoutMs: 1_000,
    requireProcessTreeExit: true,
  }).then(
    (code) => {
      outcome = { code };
      return outcome;
    },
    (error) => {
      outcome = { error };
      return outcome;
    },
  );
  children.push({ label, stop, completion });
  return {
    assertRunning() {
      if (!outcome) {
        return;
      }
      // This is pre-readiness output from a synthetic, credential-free child.
      // Keep only bounded error lines, never the raw log or generated config.
      const detail = startupOutput
        .split(/\r?\n/u)
        .filter((line) =>
          /error|failed|invalid|refused|blocked|cannot|could not|requires|^\s*- (?:agents|gateway|models|plugins|tools)[.:]/iu.test(line),
        )
        .slice(-8)
        .map((line) =>
          line
            .replaceAll(root, "<fixture>")
            .replaceAll("synthetic-fixture", "<mock-key>")
            .slice(0, 350),
        )
        .join(" | ");
      const status = outcome.code ?? outcome.error?.code ?? "unknown";
      throw new Error(`${label} exited before readiness (${status})${detail ? `: ${detail}` : ""}`);
    },
    ready() {
      capturingStartup = false;
      startupOutput = "";
    },
  };
}

async function waitForHttp(port, route, child) {
  const deadline = Date.now() + 120_000;
  while (Date.now() < deadline) {
    cancellation.signal.throwIfAborted();
    child.assertRunning();
    const response = await fetch(`http://127.0.0.1:${port}/${route}`, {
      signal: AbortSignal.timeout(1_000),
    }).catch(() => null);
    await response?.body?.cancel();
    if (response?.ok) {
      child.ready();
      return;
    }
    await delay(200, undefined, { signal: cancellation.signal });
  }
  throw new Error(`Timed out waiting for /${route}`);
}

function openControlClient(port) {
  socket = new WebSocket(`ws://127.0.0.1:${port}`, {
    origin,
    headers: {
      "x-forwarded-for": "203.0.113.10",
      "x-forwarded-proto": "https",
      "x-forwarded-user": user,
    },
  });
  const frames = [];
  let socketError;
  socket.on("message", (data) => frames.push(JSON.parse(data.toString())));
  socket.on("error", (error) => {
    socketError = error;
  });

  async function waitFor(predicate, label, timeoutMs = 30_000) {
    const deadline = Date.now() + timeoutMs;
    while (Date.now() < deadline) {
      const frame = frames.find(predicate);
      if (frame) {
        return frame;
      }
      if (socketError || socket.readyState === WebSocket.CLOSED) {
        throw socketError ?? new Error(`WebSocket closed while waiting for ${label}`);
      }
      await delay(50, undefined, { signal: cancellation.signal });
    }
    throw new Error(`Timed out waiting for ${label}`);
  }

  return {
    waitFor,
    async rpc(method, params) {
      const id = randomUUID();
      socket.send(JSON.stringify({ type: "req", id, method, params }));
      const frame = await waitFor((item) => item.type === "res" && item.id === id, method);
      assert(frame.ok, `${method} refused (${frame.error?.code ?? "unknown"})`);
      return frame.payload;
    },
  };
}

try {
  if (selfTest) {
    await testMockHandshake();
  } else {
    await runSmoke();
  }
} catch (error) {
  console.error("Docker smoke failed at " + stage + ": " + error.message.split("\n")[0]);
  process.exitCode = 1;
  await reportFailureEvidence();
} finally {
  mockGate?.closeAllConnections();
  mockGate?.close();
  socket?.terminate();
  for (const child of children.reverse()) {
    child.stop.abort();
    const outcome = await child.completion;
    if (outcome.error && outcome.error.code !== "ABORT_ERR") {
      console.error("Could not confirm " + child.label + " cleanup");
      process.exitCode = 1;
    }
  }
  try {
    if (dockerReady) {
      const ids = await docker("ps", "-aq", "--no-trunc", "--filter", containerFilter,
        "--filter", "label=openclaw.sandbox=1");
      if (ids) {
        await docker("rm", "-f", ...ids.split("\n"));
      }
    }
  } catch {
    console.error("Could not clean up Docker containers with " + containerFilter);
    process.exitCode = 1;
  } finally {
    await fs.rm(root, { recursive: true, force: true });
  }
}
if (proof && !process.exitCode) {
  console.log(JSON.stringify(proof, null, 2));
}

async function runSmoke() {
  const dockerVersion = await docker("version", "--format", "{{.Server.Version}}");
  assert(dockerVersion, "Docker daemon did not report a server version");
  dockerReady = true;
  const imageId = await docker("image", "inspect", "--format", "{{.Id}}", image);
  assert.match(imageId, /^sha256:[0-9a-f]{64}$/u);

  stage = "isolated mock and Gateway startup";
  await fs.mkdir(state);
  await fs.mkdir(workspace);
  const mockPort = await freePort();
  let gatewayPort = await freePort();
  while (gatewayPort === mockPort) {
    gatewayPort = await freePort();
  }
  const cfg = {
    agents: {
      defaults: {
        workspace,
        // Off deliberately: the authenticated role must supply the requirement.
        sandbox: {
          mode: "off",
          backend: "docker",
          scope: "session",
          workspaceAccess: "none",
          docker: { image, containerPrefix, network: "none" },
        },
      },
    },
    gateway: {
      mode: "local",
      bind: "loopback",
      port: gatewayPort,
      trustedProxies: ["127.0.0.1"],
      auth: {
        mode: "trusted-proxy",
        identityScopes: { [user]: scopes },
        trustedProxy: { userHeader: "x-forwarded-user", allowLoopback: true, allowUsers: [user] },
      },
      controlUi: { enabled: false, allowedOrigins: [origin], sessionObserver: false },
      roles: {
        default: role,
        definitions: {
          [role]: { sandbox: "required", sessions: { others: "none" }, agents: "*", scopes },
        },
      },
    },
    tools: { allow: ["exec"], codeMode: { enabled: false }, elevated: { enabled: false } },
  };
  await startFixtureMock(mockPort);
  applyMockOpenAiModelConfig(cfg, { mockPort: mockGate.address().port });
  cfg.agents.defaults.modelPolicy = { allow: [cfg.agents.defaults.model.primary] };
  await fs.writeFile(configPath, JSON.stringify(cfg), { mode: 0o600 });
  const gatewayRunning = start(
    "Gateway",
    ["dist/index.js", "gateway", "--bind", "loopback", "--port", String(gatewayPort)],
    env,
  );
  await waitForHttp(gatewayPort, "readyz", gatewayRunning);

  stage = "proxy-authenticated session creation";
  const control = openControlClient(gatewayPort);
  await control.waitFor((frame) => frame.event === "connect.challenge", "connect challenge");
  const hello = await control.rpc("connect", {
    minProtocol: 4,
    maxProtocol: 4,
    client: { id: "openclaw-control-ui", mode: "webchat", version: "1.0.0", platform: "web" },
    role: "operator",
    scopes: [],
  });
  assert.equal(hello.auth.method, "trusted-proxy");
  assert.equal(hello.auth.roleAllowsAdmin, false);
  assert.equal(hello.auth.sessionCap, "none");
  assert(!hello.auth.scopes.includes("operator.admin"));
  const session = await control.rpc("sessions.create", { agentId: "main", key });
  assert.equal(session.key, key);
  assert.equal(typeof session.sessionId, "string");
  assert.equal(session.entry.sandbox, "required");
  const actor = session.entry.createdActor;
  assert.equal(actor?.type, "human");
  assert.equal(actor.source, "profile");
  assert.equal(typeof actor.id, "string");
  assert.notEqual(actor.id, "gateway-owner");
  // Required sessions use the authenticated creator profile as the isolation subject.
  // The randomized workspace makes that profile scope unique to this fixture session.
  const scope = `agent:main:principal:${scopeHash(actor.id)}:workspace:${scopeHash(workspace)}`;

  stage = "normal session exec";
  executionWindow = { since: new Date().toISOString(), scope };
  const sent = await control.rpc("chat.send", {
    sessionKey: key,
    message: "Run the synthetic Docker smoke test.",
    idempotencyKey: runId,
  });
  assert.equal(sent.runId, runId);
  const { payload: terminal } = await control.waitFor(
    (frame) =>
      frame.event === "chat" &&
      frame.payload?.runId === runId &&
      ["final", "error", "aborted"].includes(frame.payload.state),
    "terminal chat event",
    120_000,
  );
  assert(matchingResult, "model did not receive the result of the scripted exec call");
  assert.equal(terminal.state, "final");
  assert.equal(terminal.sessionKey, key);
  assert(terminal.message?.content?.some((part) => part.type === "text" && part.text === marker));

  stage = "daemon command correlation";
  const events = await readDockerEvents(executionWindow);
  const started = events.filter(
    ({ Action, Actor }) =>
      smokeCommandStart.test(Action) &&
      Actor.Attributes["openclaw.sessionKey"] === scope &&
      Actor.Attributes["openclaw.sandbox"] === "1",
  );
  assert.equal(started.length, 1, "expected one daemon exec_start for the exact smoke command");
  const startEvent = started[0];
  const containerId = startEvent.Actor.ID;
  const dockerExecId = startEvent.Actor.Attributes.execID;
  assert.match(containerId, /^[0-9a-f]{64}$/u);
  assert.match(dockerExecId, /^[0-9a-f]{64}$/u);
  const died = events.find(
    ({ Action, Actor }) =>
      Action === "exec_die" &&
      Actor.ID === containerId &&
      Actor.Attributes.execID === dockerExecId &&
      Actor.Attributes["openclaw.sessionKey"] === scope,
  );
  assert.equal(died?.Actor.Attributes.exitCode, "0", "matching daemon exec_die must show exit 0");
  const actualImage = await docker("inspect", "--format", "{{.Image}}", containerId);
  assert.equal(actualImage, imageId);

  proof = {
    ok: true,
    dockerVersion,
    imageId,
    gateway: { version: hello.server.version, auth: hello.auth.method, role, principal: user },
    session: { key, id: session.sessionId, profileId: actor.id, sandbox: session.entry.sandbox },
    invocation: { runId, callId, tool: "exec", arguments: toolArgs },
    daemon: {
      containerId,
      execId: dockerExecId,
      sessionScope: scope,
      start: startEvent.Action,
      finish: died.Action,
      exitCode: Number(died.Actor.Attributes.exitCode),
    },
  };
}

async function startFixtureMock(mockPort) {
  const item = {
    id: "fc_docker_smoke",
    call_id: callId,
    type: "function_call",
    name: "exec",
    arguments: JSON.stringify(toolArgs),
  };
  // Use the upstream mock's scripted Responses API; only the first request can issue a tool call.
  await fs.writeFile(
    mockScript,
    JSON.stringify({
      responses: [
        {
          events: [
            { type: "response.output_item.added", item: { ...item, arguments: "" } },
            { type: "response.function_call_arguments.delta", delta: item.arguments },
            { type: "response.output_item.done", item },
            {
              type: "response.completed",
              response: {
                id: "resp_docker_smoke",
                status: "completed",
                output: [item],
                usage: { input_tokens: 10, output_tokens: 10, total_tokens: 20 },
              },
            },
          ],
        },
        { text: marker },
      ],
      default: { text: "UNEXPECTED_EXTRA_INFERENCE" },
    }),
  );

  const mockRunning = start("mock", ["scripts/e2e/mock-openai-server.mjs"], {
    ...env,
    MOCK_PORT: String(mockPort),
    MOCK_RESPONSE_CONTROL: mockScript,
  });
  await waitForHttp(mockPort, "health", mockRunning);
  mockGate = await startMockGate(mockPort);
}

async function testMockHandshake() {
  stage = "mock handshake self-test";
  await startFixtureMock(await freePort());
  const request = (input, stream = false) => fetch("http://127.0.0.1:" + mockGate.address().port + "/v1/responses", {
    method: "POST",
    body: JSON.stringify({ input, stream, tools: [{ type: "function", name: "exec" }] }),
  });
  const first = await request([]);
  assert.equal(first.status, 200);
  const { output } = await first.json();
  assert.equal(output[0].call_id, callId);
  assert.equal(output[0].name, "exec");
  assert.deepEqual(JSON.parse(output[0].arguments), toolArgs);

  for (const input of [
    [],
    [{ type: "function_call_output", call_id: "call_wrong", output: "test" }],
    [{ type: "function_call_output", call_id: callId }],
  ]) {
    const rejected = await request(input);
    assert.equal(rejected.status, 422);
    assert(!(await rejected.text()).includes(marker));
  }

  const accepted = await request(
    [{ type: "function_call_output", call_id: callId, output: "test" }],
    true,
  );
  assert.equal(accepted.status, 200);
  assert.match(accepted.headers.get("content-type"), /^text\/event-stream/u);
  const events = (await accepted.text()).split("\n")
    .filter((line) => line.startsWith("data: {"))
    .map((line) => JSON.parse(line.slice(6)));
  const completion = events.find((event) => event.type === "response.completed");
  assert.equal(completion.response.output[0].content[0].text, marker);
  console.log("Mock handshake passed: missing and wrong IDs rejected; matching ID accepted");
}
