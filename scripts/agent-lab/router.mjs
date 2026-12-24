import { nativePart, wirePart } from "./native-receipt.mjs";
import { createRequire } from "node:module";
import { randomBytes, createHash, randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import http from "node:http";
import assert from "node:assert/strict";
import {
  ratedUsage,
  profile,
  endpoint,
  model as haiku,
  provider,
} from "../clawrouter/bedrock-au.mjs";
const check = process.argv[2] === "--check-bedrock";
const prodCheck = check && process.argv[3];
const probe = process.argv[2] === "--bedrock-probe";
const persistent = process.argv[2] === "--bedrock";
const bedrock = check || probe || persistent;
const synthetic =
  "Synthetic inventory. Sort G5=2, B3=12, A2=2, H9=100, Z1=0 by quantity descending then SKU ascending. Reply only with comma-separated SKUs.";
const fixture = probe && process.argv[3] === "--fixture";
if (probe && !fixture && !process.env.CREDENTIALS_DIRECTORY)
  throw Error("Bedrock test credential required");
const key =
  check || fixture
    ? "fake-au-grant"
    : bedrock
      ? readFileSync(
          process.env.CREDENTIALS_DIRECTORY + "/bedrock",
          "utf8",
        ).trim()
      : null;
if ((probe || persistent) && !fixture && !/^ABSK[A-Za-z0-9+/=_-]+$/.test(key))
  throw Error("Invalid Bedrock key");
let attempts = 0;
// This lab serializes requests. Consume exactly one permit per funded dispatch.
let permit = false;
const {
  Miniflare,
  convertV4MiniflareOptions,
  Response: RuntimeResponse,
} = createRequire(process.cwd() + "/package.json")("miniflare");
const candidate = bedrock ? "/opt/arc-router-lab/native-au.mjs" : "/opt/arc-router-lab/candidate.mjs";
const route = "native/bedrock-au/v1/messages";
const hash = (x) => createHash("sha256").update(x).digest("hex");
if (
  hash(readFileSync(prodCheck || candidate)) !==
  (bedrock ? "a9b98f4584b8f6180a02aabcadd243acd494397d5fd77eea44e32a75a278244d" : "c72acbf9b59209a7fdcea3348e371daea71dcb936e44a208676b2b097a5ccab6")
)
  throw Error("Router digest mismatch");
const admin = randomBytes(32).toString("hex"),
  secret = randomBytes(32).toString("hex");
const model = "minicpm5-15b-a2.5b:q4_k_m",
  name = bedrock ? haiku : "ollama/configured";
const host = process.env.LAB_ROUTER_HOST ?? "bbc123";
assert.ok(["bbc123", "bst234"].includes(host));
const studio = host === "bst234";
if (studio && probe && !fixture) throw Error("Studio does not support billed probes");
const tenant = studio ? "c235hc" : "c7k2mq";
const policy = "box_" + host;
const label = studio ? "Pip" : "Scout";
const localModel = persistent ? "claude-haiku-5-5" : studio ? "pip-local" : "scout-local";
const token = "clawrouter-live-" + policy + "_key-" + secret;
// The writer persists each half independently. Only wait here for the local ACK.
const waiting = new Map();
const offline = check && (await import("./check-meter.mjs")).fixture(tenant);
const streamTest = check && process.argv.includes("--stream");
const directTest = check && process.argv[4] === "--direct";
async function persist(part) {
  // Only retry the same receipt. A lost acknowledgement never repeats inference.
  for (let attempt=0; ; attempt++) {
    try {
      const reply = await billing("/queue",part);
      assert.equal(typeof reply.queued,"boolean");
      return;
    } catch (err) {
      if (attempt === 2) throw err;
      await new Promise(resolve => setTimeout(resolve, 50 * (attempt + 1)));
    }
  }
}
async function receive(req) {
  try {
    assert.equal(req.url, "https://meter.internal/usage");
    assert.equal(req.method, "POST");
    const part = nativePart(await req.json(), tenant, policy);
    if (persistent) await persist(part);
    if (offline) offline.meter.record(part);
    waiting.get(part.id)?.(part);
    return new RuntimeResponse(null,{status:204});
  } catch {
    return new RuntimeResponse(null,{status:503});
  }
}
function expectReceipt(id) {
  return new Promise(resolve => waiting.set(id,resolve));
}
async function finish(wire, pending) {
  let timer;
  try {
    if (persistent) await persist(wire);
    if (offline) offline.meter.record(wire);
    const native = await Promise.race([pending,new Promise((_,reject) => {
      timer = setTimeout(() => reject(Error("Missing receipt")),8000);
    })]);
    assert.equal(native.inputTokens,wire.inputTokens);
    assert.equal(native.outputTokens,wire.outputTokens);
    return ratedUsage(wire.inputTokens,wire.outputTokens,native.costMicros);
  } finally {
    clearTimeout(timer);
    waiting.delete(wire.id);
  }
}
const mf = new Miniflare(
  convertV4MiniflareOptions({
    host: "127.0.0.1",
    workers: [
      {
        name: "local",
        modulesRoot: "/opt/arc-router-lab",
        modules: [
          ...(directTest ? [{
            type:"ESModule",path:"/opt/arc-router-lab/queue-failure.mjs",
            contents:`import worker from "./native-au.mjs";
              export * from "./native-au.mjs";
              export default {...worker,fetch(req,env,ctx) {
                return worker.fetch(req,{...env,USAGE_QUEUE:{async send(){throw Error("offline")}}},ctx);
              }};`,
          }] : []),
          {
            type: "ESModule",
            path: candidate,
            ...(prodCheck ? {contents:readFileSync(prodCheck,"utf8")} : {}),
          },
        ],
        compatibilityDate: "2026-06-05",
        compatibilityFlags: ["enable_request_signal"],
        kvNamespaces: ["POLICY_KV"],
        r2Buckets: ["CONTENT_ARCHIVE"],
        durableObjects: Object.fromEntries(
          Object.entries({
            ACCESS_CONTROL: "PolicyBindingIndexObject",
            BUDGET_LEDGER: "BudgetLedgerObject",
            USAGE_LEDGER: "UsageLedgerObject",
            GRANT_CREDENTIALS: "GrantCredentialObject",
            CONTENT_CLEANUP: "ContentArchiveCleanupObject",
          }).map(([k, className]) => [k, { className, useSQLite: true }]),
        ),
        bindings: {
          CLAWROUTER_ADMIN_TOKEN_SHA256: hash(admin),
          CLAWROUTER_CONTENT_RETENTION_DEFAULT: "false",
          CLAWROUTER_DEPLOY_ENV: "staging",
          ...(bedrock
            ? {}
            : {
                OLLAMA_BASE_URL: "https://ollama.invalid",
                OLLAMA_MODEL: model,
                OLLAMA_API_KEY: "local-only",
              }),
        },
        ...(bedrock && {serviceBindings:{METRONOME_WRITER:receive}}),
        queueConsumers: { usage: { maxBatchSize: 1, maxBatchTimeout: 0 } },
        queueProducers: { USAGE_QUEUE: "usage" },
        outboundService: async (req) => {
          const body = await req.json();
          if (bedrock) {
            if (persistent && !permit) return new RuntimeResponse("denied", {status:403});
            permit = false;
            attempts++;
            if (
              req.url !== endpoint ||
              req.method !== "POST" ||
              req.headers.get("authorization") !== "Bearer " + key ||
              (!persistent && attempts > 1)
            )
              return new RuntimeResponse("denied", { status: 403 });
            if (body.model !== profile || req.headers.get("anthropic-version") !== "2023-06-01")
              return new RuntimeResponse("invalid route", {status:400});
            if (check || fixture) {
              assert.equal(body.messages[0].content, check ? "Synthetic test" : synthetic);
              if (check) assert.equal(body.thinking.type, "disabled");
              if (streamTest) {
                assert.equal(body.stream,true);
                const chunks = [
                  {type:"message_start",message:{id:"msg_lab",type:"message",role:"assistant",model:profile,
                    content:[],stop_reason:null,usage:{input_tokens:8,output_tokens:0}}},
                  {type:"content_block_start",index:0,content_block:{type:"text",text:""}},
                  {type:"content_block_delta",index:0,delta:{type:"text_delta",text:"ok"}},
                  {type:"content_block_stop",index:0},
                  {type:"message_delta",delta:{stop_reason:"end_turn",stop_sequence:null},usage:{output_tokens:1}},
                  {type:"message_stop"}
                ];
                return new RuntimeResponse(chunks.map(e=>"event: "+e.type+"\ndata: "+JSON.stringify(e)+"\n\n").join(""),
                  {headers:{"content-type":"text/event-stream"}});
              }
              return RuntimeResponse.json({
                id:"msg_lab", type:"message", role:"assistant", model:profile,
                content:[{type:"text",text:check ? "ok" : "H9,B3,A2,G5,Z1"}],
                stop_reason:"end_turn",stop_sequence:null,
                usage:{input_tokens:check?8:51,output_tokens:check?1:12},
              });
            }
            if (!persistent && (body.messages.length !== 1 || body.messages[0].content !== synthetic || body.system || body.tools))
              return new RuntimeResponse("denied",{status:403});
            console.log(label, "Bedrock Messages",body.thinking?.type ?? "default",body.output_config?.effort ?? "default", "stream", Boolean(body.stream));
            const upstream = await fetch(endpoint, {
              method:"POST", redirect:"error", signal:AbortSignal.timeout(60000),
              headers:{authorization:"Bearer "+key,"content-type":"application/json","anthropic-version":"2023-06-01"},
              body:JSON.stringify(body),
            });
            console.log("Bedrock AU HTTP",upstream.status);
            if (!upstream.ok) {
              const err = await upstream.json().catch(()=>({}));
              console.error("AWS error category",String(err.__type ?? err.error?.type ?? "unknown").replace(/[^a-zA-Z_]/g,"").slice(0,60));
              return RuntimeResponse.json({type:"error",error:{type:"api_error",message:"Bedrock rejected request"}},{status:upstream.status});
            }
            return new RuntimeResponse(await upstream.arrayBuffer(),{headers:{"content-type":upstream.headers.get("content-type")}});
          }
          if (
            req.url !== "https://ollama.invalid/v1/chat/completions" ||
            body.model !== model ||
            req.method !== "POST"
          )
            return new RuntimeResponse("denied", { status: 403 });
          const result = await fetch(
            "http://127.0.0.1:11434/v1/chat/completions",
            {
              method: "POST",
              body: JSON.stringify(body),
              headers: { "content-type": "application/json" },
              redirect: "error",
              signal: AbortSignal.timeout(180000),
            },
          );
          return RuntimeResponse.json(await result.json(), {
            status: result.status,
          });
        },
      },
    ],
  }),
);
async function send(path, body, key = admin, method = body ? "POST" : "GET", id) {
  const r = await mf.dispatchFetch("https://test.local/v1/" + path, {
    method,
    headers: {
      "content-type": "application/json",
      authorization: "Bearer " + key,
      ...(id && {"x-request-id":id}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json();
  if (!r.ok) throw Error("Router " + r.status + " " + data.error?.code);
  return data;
}
if (bedrock)
  await send(
    "admin/upstream-grants/tenants/" + tenant + "/" + provider + "?mode=replace",
    { provider, kind: "api_key", credential: key, enabled: true },
    admin,
    "PUT",
  );
await send(
  "admin/policies/" + policy,
  {
    providers: [bedrock ? provider : "ollama"],
    grantRouting: { environmentFallback: !bedrock, failover: false },
    models: [name],
    tenantId: tenant,
    retainRequestContent: false,
    budgetMode: "reserve",
    monthlyBudgetMicros: persistent ? 225000 : 1000000,
    ...(!bedrock && { requestCostMicros: 0 }),
  },
  admin,
  "PUT",
);
await send("admin/credentials", {
  credentialId: policy + "_key",
  policyId: policy,
  secretSha256: hash(secret),
  name: label,
});

function counts(usage) {
  const {input_tokens,output_tokens}=usage;
  assert.ok(!usage.cache_creation_input_tokens && !usage.cache_read_input_tokens);
  return {prompt_tokens:input_tokens,completion_tokens:output_tokens,total_tokens:input_tokens+output_tokens};
}
if (check) {
  try {
    const request = {model:name,messages:[{role:"user",content:"Synthetic test"}],
      max_tokens:256,thinking:{type:"disabled"},stream:false};
    await assert.rejects(send(route,{...request,model:provider+"/global.anthropic.claude-haiku-5-5"},token));
    assert.equal(attempts,0);
    const id="scout-"+randomUUID();
    assert.ok((await offline.meter.reserve({id,paired:true})).paired);
    const pending=expectReceipt(id);
    const result=await mf.dispatchFetch("https://test.local/v1/"+route,{
      method:"POST",headers:{"content-type":"application/json",authorization:"Bearer "+token,"x-request-id":id},
      body:JSON.stringify({...request,stream:streamTest}),
    });
    assert.equal(result.status,200);
    const wire=await result.text();
    assert.equal((await finish(wirePart(id,wire,streamTest),pending)).usdNanos,1430);
    await offline.meter.flush();
    assert.equal(offline.events.length,1);
    assert.equal(offline.events[0].transaction_id,id);
    assert.equal(offline.events[0].customer_id,tenant);
    assert.equal(offline.events[0].properties.amount_aud_1e8,"215");
    assert.match(wire,/"text":"ok"/);
    assert.equal(attempts,1);
    console.log("PASS: tenant grant, AU Messages, disabled thinking and token accounting");
  } finally {await mf.dispose()}
  process.exit(0);
}
const auth = readFileSync(studio ? "/run/arc-router-lab/studio-key" : "/run/arc-router-lab/key", "utf8").trim();
function billing(path, data) {
  return new Promise((resolve, reject) => {
    const req = http.request(
      {
        socketPath: "/run/arc-billing/billing.sock",
        path: studio ? "/studio" + path : path,
        method: data ? "POST" : "GET",
        signal: AbortSignal.timeout(30000),
      },
      (res) => {
        let raw = "";
        res.on("data", (c) => (raw += c));
        res.on("end", () => {
          try {
            if (res.statusCode !== 200) throw Error();
            resolve(JSON.parse(raw));
          } catch {
            reject(Error("Billing failed"));
          }
        });
      },
    );
    req.on("error", reject);
    req.end(data ? JSON.stringify(data) : undefined);
  });
}
let busy = false;
http
  .createServer(async (req, res) => {
    if (req.method === "GET" && req.url === "/health") return res.end("ready");
    if (
      req.method !== "POST" ||
      req.url !== (persistent ? "/v1/messages" : "/v1/chat/completions") ||
      (req.headers.authorization !== "Bearer " + auth && req.headers["x-api-key"] !== auth)
    )
      return res.writeHead(403).end();
    if (busy) return res.writeHead(429).end();
    busy = true;
    let step = "input";
    const id = (studio ? "inference-" : "scout-") + randomUUID();
    const initialAttempts = attempts;
    try {
      let raw = "";
      for await (const buf of req) {
        raw += buf;
        if (raw.length > 200000) return res.writeHead(413).end();
      }
      const request = JSON.parse(raw);
      if (request.model !== localModel || !Array.isArray(request.messages))
        return res.writeHead(400).end();
      if (
        probe &&
        (attempts ||
          !request.messages.some(
            (m) =>
              m.role === "user" &&
              JSON.stringify(m.content).includes(synthetic),
          ))
      )
        return res.writeHead(403).end();
      if (persistent && (!Number.isInteger(request.max_tokens) || request.max_tokens < 1 ||
          request.max_tokens > 1536 || request.cache_control || raw.includes('"cache_control"')))
        return res.writeHead(400).end("Unsupported token limit or cache setting");
      const started = Date.now();
      step = "balance";
      if (persistent || (probe && !fixture)) {
        const hold=await billing("/reserve", {id, paired:persistent});
        if (!hold.funded) return res.writeHead(402).end();
        if (persistent && hold.paired !== true) {
          await billing("/release",{id});
          throw Error("Paired billing required");
        }
      }
      const pending=bedrock && expectReceipt(id);
      const admitted = Date.now();
      step = "router";
      if (persistent) {
        permit = true;
        const response = await mf.dispatchFetch("https://test.local/v1/"+route,{
          method:"POST", headers:{"content-type":"application/json",authorization:"Bearer "+token,"x-request-id":id},
          body:JSON.stringify({...request,model:name}),
        });
        const wire = await response.text();
        if (!response.ok) throw Error("Router "+response.status+" rejected");
        const completed = Date.now();
        step="meter";
        const charge = await finish(wirePart(id,wire,request.stream),pending);
        console.log(label,"timing ms",id,name,charge.costMicros,"microUSD",JSON.stringify({admission:admitted-started,inference:completed-admitted,ledger:Date.now()-completed}));
        return res.writeHead(200,{"content-type":request.stream?"text/event-stream":"application/json"}).end(wire);
      }
      const r = probe ? await send(route,{model:name,messages:[{role:"user",content:synthetic}],max_tokens:256,stream:false},token,"POST",id)
        : await send("chat/completions",{model:name,messages:request.messages,max_tokens:256,stream:false},token,"POST",id);
      const probeWire=probe && wirePart(id,JSON.stringify(r),false);
      if(probe){
        r.choices=[{message:{content:r.content[0].text},finish_reason:"stop"}];
        r.usage=counts(r.usage);
      }
      const completed = Date.now();
      const answer = r.choices[0].message.content;
      const tokens = r.usage.total_tokens;
      const calls = r.choices[0].message.tool_calls;
      if ((!answer && !calls?.length && r.choices[0].finish_reason !== "length") || !Number.isSafeInteger(tokens) || tokens < 1) throw Error();
      step = "meter";
      if (probe) {
        const charge = await finish(probeWire,pending);
        if (!fixture) await billing("/inference", { id, tokens, ...charge });
        console.log(label, "timing ms", id, name, tokens, JSON.stringify({ admission: admitted-started, inference: completed-admitted, ledger: Date.now()-completed, total: Date.now()-started }));
      }
      console.log(label, "completion via ClawRouter", tokens, "tokens");
      if (!request.stream)
        return res
          .writeHead(200, { "content-type": "application/json" })
          .end(JSON.stringify(r));
      res.writeHead(200, { "content-type": "text/event-stream" });
      const chunk = {
        id,
        created: Math.floor(Date.now() / 1000),
        model: localModel,
        object: "chat.completion.chunk",
      };
      for (const part of [
        {
          choices: [
            {
              index: 0,
              delta: { role: "assistant", content: answer, tool_calls: calls?.map((call,index)=>({...call,index})) },
              finish_reason: null,
            },
          ],
        },
        {
          choices: [
            { index: 0, delta: {}, finish_reason: r.choices[0].finish_reason },
          ],
          usage: r.usage,
        },
      ])
        res.write("data: " + JSON.stringify({ ...chunk, ...part }) + "\n\n");
      res.end("data: [DONE]\n\n");
    } catch (error) {
      if (persistent && step === "router" && attempts === initialAttempts && /^Router 4(00|13) /.test(error.message)) {
        await billing("/release", { id }).catch(() => {});
        return res.writeHead(400).end("Invalid or oversized text request");
      }
      console.error(label, "request failed at", step, /^Router [45]\d\d /.test(error.message) ? error.message.slice(0,10) : "");
      res.writeHead(502).end();
    } finally {
      permit = false;
      waiting.delete(id);
      busy = false;
    }
  })
  .listen(studio ? 32920 : 32919, "127.0.0.1");
