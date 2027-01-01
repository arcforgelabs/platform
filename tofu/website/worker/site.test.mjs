// node --test tofu/website/worker/site.test.mjs — a fake R2 bucket and a
// node:sqlite stand-in for D1; no network.
import { test } from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import site, { CONSENT, ENQUIRY, NOTIFY_PRODUCTS, TRIAL, candidates, cleanPath, derToRaw, RATE_LIMIT, handleForm, handleMailEvents, handleNotify, parseRedirects, syncSendGrid } from "./site.mjs";

function bucket(files) {
  const object = (key, withBody) => {
    if (!(key in files)) return null;
    const o = { key, size: files[key].length, httpEtag: `"${key}"`, text: async () => files[key] };
    if (withBody) o.body = files[key];
    return o;
  };
  return {
    async head(key) { return object(key, false); },
    async get(key, options = {}) {
      const o = object(key, true);
      const inm = options.onlyIf?.get?.("If-None-Match");
      if (o && inm && inm === o.httpEtag) delete o.body;
      return o;
    },
  };
}

// The parts of the D1 binding the Worker uses, on node:sqlite. No tables:
// the Worker makes them on first use.
function d1() {
  const db = new DatabaseSync(":memory:");
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => { const r = db.prepare(sql).run(...args); return { meta: { last_row_id: Number(r.lastInsertRowid), changes: Number(r.changes) } }; },
  });
  return { raw: db, prepare: (sql) => stmt(sql), batch: async (list) => { const out = []; for (const s of list) out.push(await s.run()); return out; } };
}

const REDIRECTS = "# comment\n/login /contact 302\n/agents / 301\n/third-party-notices /legal/notices 301\n";
const files = {
  "index.html": "<h1>home</h1>",
  "404.html": "<h1>missing</h1>",
  "contact.html": "<h1>contact</h1>",
  "privacy.html": "<h1>privacy</h1>",
  "privacy/dictate.html": "<h1>dictate privacy</h1>",
  "download/index.html": "<h1>download</h1>",
  "assets/site.css": "body{}",
  "robots.txt": "User-agent: *",
  "_redirects": REDIRECTS,
  "_headers": "/*\n",
};
const env = () => ({ SITE_BUCKET: bucket(files), DB: d1() });
const get = (path, init, e = env()) => site.fetch(new Request(`https://arcforge.au${path}`, init), e);

test("clean URLs serve the same files as the Replit server", async () => {
  for (const [path, body] of [["/", "<h1>home</h1>"], ["/contact", "<h1>contact</h1>"], ["/contact/", "<h1>contact</h1>"],
    ["/contact.html", "<h1>contact</h1>"], ["/privacy", "<h1>privacy</h1>"], ["/privacy/dictate", "<h1>dictate privacy</h1>"],
    ["/download", "<h1>download</h1>"], ["/download/", "<h1>download</h1>"]]) {
    const r = await get(path);
    assert.equal(r.status, 200, path);
    assert.equal(r.headers.get("Content-Type"), "text/html; charset=utf-8", path);
    assert.equal(await r.text(), body, path);
  }
});

test("candidates keep prod_server.py's order", () => {
  assert.deepEqual(candidates("/"), ["index.html"]);
  assert.deepEqual(candidates("/contact"), ["contact", "contact.html", "contact/index.html"]);
  assert.deepEqual(candidates("/download/"), ["download.html", "download/index.html"]);
});

test("every response has the security headers; assets cache for an hour", async () => {
  const css = await get("/assets/site.css");
  assert.equal(css.headers.get("Content-Type"), "text/css; charset=utf-8");
  assert.equal(css.headers.get("Cache-Control"), "public, max-age=3600");
  const page = await get("/");
  assert.equal(page.headers.get("Cache-Control"), "public, max-age=300");
  for (const r of [css, page, await get("/nope"), await get("/agents")]) {
    assert.equal(r.headers.get("X-Content-Type-Options"), "nosniff");
    assert.equal(r.headers.get("X-Frame-Options"), "SAMEORIGIN");
    assert.equal(r.headers.get("Referrer-Policy"), "strict-origin-when-cross-origin");
    assert.equal(r.headers.get("Strict-Transport-Security"), "max-age=63072000; includeSubDomains");
  }
});

test("redirects come from the bucket's _redirects and keep the query", async () => {
  let r = await get("/login");
  assert.equal(r.status, 302);
  assert.equal(r.headers.get("Location"), "https://arcforge.au/contact");
  r = await get("/third-party-notices?x=1");
  assert.equal(r.status, 301);
  assert.equal(r.headers.get("Location"), "https://arcforge.au/legal/notices?x=1");
});

test("parseRedirects skips comments, bad lines and odd status codes", () => {
  const t = parseRedirects("# c\n/a /b\n/c /d 301 # note\nbad line\n/e /f 200\n");
  assert.deepEqual([...t.entries()], [["/a", { to: "/b", status: 302 }], ["/c", { to: "/d", status: 301 }]]);
});

test("unknown paths, underscore files and traversal get the site's 404 page", async () => {
  for (const path of ["/nope", "/_redirects", "/_headers", "/assets/../_redirects", "/%2e%2e/x", "/%zz"]) {
    const r = await get(path);
    assert.equal(r.status, 404, path);
    assert.equal(r.headers.get("Cache-Control"), "no-store", path);
    assert.equal(await r.text(), "<h1>missing</h1>", path);
  }
  assert.equal(cleanPath("/a/_b"), null);
});

test("HEAD has no body; a matching ETag gets 304", async () => {
  const head = await get("/contact", { method: "HEAD" });
  assert.equal(head.status, 200);
  assert.equal(await head.text(), "");
  const r = await get("/contact", { headers: { "If-None-Match": '"contact.html"' } });
  assert.equal(r.status, 304);
});

test("only GET, HEAD and the form POSTs are allowed", async () => {
  assert.equal((await get("/", { method: "POST" })).status, 405);
  assert.equal((await get("/enquiry", { method: "PUT" })).status, 405);
  assert.equal((await get("/enquiry")).status, 404);
});

test("http redirects to https", async () => {
  const r = await site.fetch(new Request("http://arcforge.au/contact"), env());
  assert.equal(r.status, 308);
  assert.equal(r.headers.get("Location"), "https://arcforge.au/contact");
});

// ---- Forms ----------------------------------------------------------------

const NOW = Date.parse("2026-11-16T02:00:00Z");
function post(path, body, headers = {}) {
  const isJson = typeof body !== "string";
  return new Request("https://arcforge.au" + path, {
    method: "POST",
    headers: { "Content-Type": isJson ? "application/json" : "application/x-www-form-urlencoded", "CF-Connecting-IP": "203.0.113.7", "User-Agent": "test", ...headers },
    body: isJson ? JSON.stringify(body) : body,
  });
}
const enquiry = { name: "Ada", email: "ada@example.com", message: "Hello", topic: "sales", _timestamp: String(NOW - 10000) };
const trial = { name: "Ada", email: "ada@example.com", business: "Example Pty Ltd", staff: "5", job: "Answer email", it_owner: "me", budget: "small" };

test("an enquiry POST through the Worker makes the tables and stores the lead", async () => {
  const e = env();
  const res = await site.fetch(post("/enquiry", enquiry), e);
  assert.equal(res.status, 200);
  assert.deepEqual(await res.json(), { ok: true });
  const row = e.DB.raw.prepare("SELECT email, topic, payload FROM enquiries").get();
  assert.equal(row.email, "ada@example.com");
  assert.equal(row.topic, "sales");
  assert.equal(JSON.parse(row.payload).client_ip, "203.0.113.7");
});

test("a url-encoded trial form keeps its list field", async () => {
  const e = env();
  const body = new URLSearchParams(trial);
  for (const s of ["Xero", "Gmail", "  "]) body.append("systems", s);
  assert.equal((await handleForm(post("/trial", body.toString()), e, TRIAL, NOW)).status, 200);
  const row = e.DB.raw.prepare("SELECT business, payload FROM trial_requests").get();
  assert.equal(row.business, "Example Pty Ltd");
  assert.deepEqual(JSON.parse(row.payload).systems, ["Xero", "Gmail"]);
});

test("bots are dropped without storing: honeypot and a too-fast timer", async () => {
  const e = env();
  for (const extra of [{ website: "spam.example" }, { _timestamp: String(NOW - 1000) }]) {
    assert.equal((await handleForm(post("/enquiry", { ...enquiry, ...extra }), e, ENQUIRY, NOW)).status, 200);
  }
  assert.equal(e.DB.raw.prepare("SELECT name FROM sqlite_master WHERE name = 'enquiries'").get(), undefined);
});

test("missing fields, a bad email, bad JSON and a large body are refused", async () => {
  const e = env();
  let res = await handleForm(post("/enquiry", { email: "ada@example.com" }), e, ENQUIRY, NOW);
  assert.equal(res.status, 400);
  assert.equal((await res.json()).detail, "Missing: name, message");
  res = await handleForm(post("/enquiry", { ...enquiry, email: "ada@example" }), e, ENQUIRY, NOW);
  assert.equal((await res.json()).detail, "Invalid email.");
  res = await handleForm(post("/enquiry", "{", { "Content-Type": "application/json" }), e, ENQUIRY, NOW);
  assert.equal(res.status, 400);
  res = await handleForm(post("/enquiry", { ...enquiry, message: "x".repeat(21 * 1024) }), e, ENQUIRY, NOW);
  assert.equal(res.status, 413);
});

test("each address gets five sends an hour, then is free again", async () => {
  const e = env();
  for (let i = 0; i < 5; i++) assert.equal((await handleForm(post("/enquiry", enquiry), e, ENQUIRY, NOW)).status, 200);
  assert.equal((await handleForm(post("/enquiry", enquiry), e, ENQUIRY, NOW)).status, 429);
  assert.equal((await handleForm(post("/enquiry", enquiry, { "CF-Connecting-IP": "198.51.100.1" }), e, ENQUIRY, NOW)).status, 200);
  assert.equal((await handleForm(post("/enquiry", enquiry), e, ENQUIRY, NOW + 3601 * 1000)).status, 200);
});

test("the visitor is asked to retry when the database fails or is not bound", async () => {
  const broken = { prepare: () => { throw new Error("D1 down"); } };
  assert.equal((await handleForm(post("/enquiry", enquiry), { DB: broken }, ENQUIRY, NOW)).status, 503);
  assert.equal((await handleForm(post("/enquiry", enquiry), {}, ENQUIRY, NOW)).status, 503);
});

// ---- Notify me ------------------------------------------------------------

const notify = { email: "Ada@Example.com", product: "personal", consent: "yes", source_path: "/pricing", _timestamp: String(NOW - 10000) };

test("a notify POST through the Worker stores one consent record", async () => {
  const e = env();
  const res = await site.fetch(post("/notify", notify), e);
  assert.equal(res.status, 200);
  const row = e.DB.raw.prepare("SELECT email, product, news, consent_version, unsubscribed_at, payload FROM notify_requests").get();
  assert.equal(row.email, "ada@example.com");
  assert.equal(row.product, "personal");
  assert.equal(row.news, 0);
  assert.equal(row.consent_version, CONSENT.version);
  assert.equal(row.unsubscribed_at, null);
  const payload = JSON.parse(row.payload);
  assert.deepEqual(payload.consent_text, CONSENT);
  assert.equal(payload.source_path, "/pricing");
  assert.equal(payload.client_ip, "203.0.113.7");
});

test("a second notify send cannot override a stop or enrol another product", async () => {
  const e = env();
  await handleNotify(post("/notify", { ...notify, news: "on" }), e, NOW);
  e.DB.raw.prepare("UPDATE notify_requests SET unsubscribed_at = 'x'").run();
  await handleNotify(post("/notify", notify), e, NOW);
  const rows = e.DB.raw.prepare("SELECT news, unsubscribed_at FROM notify_requests").all();
  assert.equal(rows.length, 1);
  assert.equal(rows[0].news, 1);
  assert.equal(rows[0].unsubscribed_at, "x");
  await handleNotify(post("/notify", { ...notify, product: "enterprise" }), e, NOW);
  assert.equal(e.DB.raw.prepare("SELECT COUNT(*) AS n FROM notify_requests").get().n, 1);
});

test("notify needs the tick, a known product and a good email; bots are dropped", async () => {
  const e = env();
  for (const [extra, detail] of [[{ consent: "" }, "Tick the box to agree to the email."], [{ product: "nope" }, "Unknown product."],
    [{ email: "ada@example" }, "Invalid email."], [{ email: "" }, "Missing: email"]]) {
    const res = await handleNotify(post("/notify", { ...notify, ...extra }), e, NOW);
    assert.equal(res.status, 400);
    assert.equal((await res.json()).detail, detail);
  }
  assert.equal((await handleNotify(post("/notify", { ...notify, website: "x" }), e, NOW)).status, 200);
  assert.equal(e.DB.raw.prepare("SELECT name FROM sqlite_master WHERE name = 'notify_requests'").get(), undefined);
});

test("notify has the same five-an-hour limit and asks for a retry when the database fails", async () => {
  const e = env();
  for (let i = 0; i < 5; i++) assert.equal((await handleNotify(post("/notify", notify), e, NOW)).status, 200);
  assert.equal((await handleNotify(post("/notify", notify), e, NOW)).status, 429);
  assert.equal((await handleNotify(post("/notify", notify), {}, NOW)).status, 503);
});

test("every notify product and news has a SendGrid list", () => {
  const tfvars = readFileSync(new URL("../sendgrid.auto.tfvars", import.meta.url), "utf8");
  const block = tfvars.match(/sendgrid_lists = \{([^}]*)\}/)[1];
  const keys = [...block.matchAll(/^\s*"?([a-z-]+)"?\s*=/gm)].map((m) => m[1]);
  assert.deepEqual(keys.sort(), [...NOTIFY_PRODUCTS, "public-signup", "news"].sort());
});

test("every catalogue box not on sale can take a notify request", () => {
  const boxes = JSON.parse(readFileSync(new URL("../../../catalogue/boxes.json", import.meta.url), "utf8"));
  // A box locked from its first price (Team, 23 Nov 2026) is on sale and shows no Notify me.
  // A bigger size (grows_from: Team Plus, Team Max, platform#814) is no
  // website plan: a Team box grows to it from the console.
  for (const [key, box] of Object.entries(boxes)) if (box.price_state === "draft" && !box.grows_from) assert.ok(NOTIFY_PRODUCTS.includes(key), key);
  // Free and Your cloud are notify-only: no catalogue row, so no build.
  for (const key of ["free", "own-cloud"]) assert.ok(!(key in boxes), key);
});

test("the website plan forms can take a notify request", async () => {
  for (const product of ["starter", "standard", "pro", "free", "own-cloud"]) {
    const e = env();
    assert.equal((await handleNotify(post("/notify", { ...notify, product }), e, NOW)).status, 200, product);
  }
});

// ---- Unsubscribe ------------------------------------------------------------

async function signedUp(e, extra = {}) {
  await handleNotify(post("/notify", { ...notify, ...extra }), e, NOW);
  return e.DB.raw.prepare("SELECT unsubscribe_token AS t FROM notify_requests WHERE product = ?").get(extra.product || "personal").t;
}

test("GET shows one button and changes nothing; POST stops every offer for the address", async () => {
  const e = env();
  const token = await signedUp(e);
  await signedUp(e, { product: "enterprise" });
  let r = await get(`/unsubscribe?t=${token}`, undefined, e);
  assert.equal(r.status, 200);
  assert.match(await r.text(), /<form method="post"/);
  assert.equal(e.DB.raw.prepare("SELECT COUNT(*) AS n FROM notify_requests WHERE unsubscribed_at IS NOT NULL").get().n, 0);
  r = await get(`/unsubscribe?t=${token}`, { method: "POST", body: "List-Unsubscribe=One-Click", headers: { "Content-Type": "application/x-www-form-urlencoded" } }, e);
  assert.equal(r.status, 200);
  assert.equal(e.DB.raw.prepare("SELECT COUNT(*) AS n FROM notify_requests WHERE unsubscribed_at IS NOT NULL").get().n, 2);
});

test("each row gets its own token; a later product request keeps the stop and the token", async () => {
  const e = env();
  const a = await signedUp(e);
  const b = await signedUp(e, { product: "enterprise" });
  assert.notEqual(a, b);
  assert.match(a, /^[A-Za-z0-9_-]{43}$/);
  await get(`/unsubscribe?t=${a}`, { method: "POST" }, e);
  await handleNotify(post("/notify", notify), e, NOW);
  const row = e.DB.raw.prepare("SELECT unsubscribe_token AS t, unsubscribed_at AS u FROM notify_requests WHERE product = 'personal'").get();
  assert.equal(row.t, a);
  assert.ok(row.u);
});

test("an unknown or malformed token gets a 404 page; other methods are refused", async () => {
  const e = env();
  await signedUp(e);
  for (const t of ["", "short", "A".repeat(43)]) assert.equal((await get(`/unsubscribe?t=${t}`, undefined, e)).status, 404);
  assert.equal((await get("/unsubscribe?t=x", { method: "PUT" }, e)).status, 405);
  assert.equal((await get(`/unsubscribe?t=${"A".repeat(43)}`, undefined, {})).status, 503);
});

// ---- SendGrid copy job and signed webhook -------------------------------------

const LISTS = JSON.stringify({ personal: "list-personal", enterprise: "list-ent", news: "list-news" });
function fakeSendGrid() {
  const calls = [];
  const impl = async (url, init) => { calls.push({ url, method: init.method, auth: init.headers.Authorization, body: JSON.parse(init.body) }); return new Response(null, { status: 202 }); };
  return { calls, impl };
}

test("the copy job does nothing until the key and the lists are set", async () => {
  const e = env();
  await signedUp(e);
  const sg = fakeSendGrid();
  assert.deepEqual(await syncSendGrid(e, sg.impl), { skipped: true });
  assert.deepEqual(await syncSendGrid({ ...e, SENDGRID_API_KEY: "SG.x", SENDGRID_LISTS: "{bad" }, sg.impl), { skipped: true });
  assert.equal(sg.calls.length, 0);
});

test("the copy job adds new rows to their lists once, and copies our stops to the global list", async () => {
  const e = { ...env(), SENDGRID_API_KEY: "SG.test", SENDGRID_LISTS: LISTS };
  await signedUp(e, { news: "yes" });
  await signedUp(e, { product: "enterprise", email: "bob@example.com" });
  await signedUp(e, { product: "team-server", email: "cy@example.com" });
  const sg = fakeSendGrid();
  assert.deepEqual(await syncSendGrid(e, sg.impl), { added: 2, stopped: 0, no_list: 1, closed: 0 });
  const puts = sg.calls.map((c) => [c.method, c.url, c.body.list_ids.join(","), c.body.contacts.map((x) => x.email).join(",")]).sort();
  assert.deepEqual(puts, [
    ["PUT", "https://api.sendgrid.com/v3/marketing/contacts", "list-ent", "bob@example.com"],
    ["PUT", "https://api.sendgrid.com/v3/marketing/contacts", "list-personal,list-news", "ada@example.com"]]);
  assert.equal(sg.calls[0].auth, "Bearer SG.test");
  const again = fakeSendGrid();
  assert.deepEqual(await syncSendGrid(e, again.impl), { added: 0, stopped: 0, no_list: 1, closed: 0 });
  const token = e.DB.raw.prepare("SELECT unsubscribe_token AS t FROM notify_requests WHERE product = 'personal'").get().t;
  await get(`/unsubscribe?t=${token}`, { method: "POST" }, e);
  const third = fakeSendGrid();
  assert.deepEqual(await syncSendGrid(e, third.impl), { added: 0, stopped: 1, no_list: 1, closed: 0 });
  assert.deepEqual(third.calls[0].body, { recipient_emails: ["ada@example.com"] });
  assert.equal(third.calls[0].url, "https://api.sendgrid.com/v3/asm/suppressions/global");
});

test("a product whose one email went out never gets new contacts; news still does", async () => {
  const e = { ...env(), SENDGRID_API_KEY: "SG.test", SENDGRID_LISTS: LISTS, SENDGRID_SENT: JSON.stringify(["personal"]) };
  await signedUp(e, { news: "yes" });
  await signedUp(e, { email: "bob@example.com" });
  const sg = fakeSendGrid();
  assert.deepEqual(await syncSendGrid(e, sg.impl), { added: 1, stopped: 0, no_list: 0, closed: 2 });
  assert.deepEqual(sg.calls.map((c) => [c.body.list_ids.join(","), c.body.contacts.map((x) => x.email).join(",")]), [["list-news", "ada@example.com"]]);
  const again = fakeSendGrid();
  assert.deepEqual(await syncSendGrid(e, again.impl), { added: 0, stopped: 0, no_list: 0, closed: 0 });
  assert.equal(again.calls.length, 0);
});

test("a SendGrid error leaves the rows to try again", async () => {
  const e = { ...env(), SENDGRID_API_KEY: "SG.test", SENDGRID_LISTS: LISTS };
  await signedUp(e);
  await assert.rejects(syncSendGrid(e, async () => new Response("no", { status: 401 })));
  assert.equal(e.DB.raw.prepare("SELECT synced_at FROM notify_requests").get().synced_at, null);
});

// A real P-256 key pair; the test signs like SendGrid (DER signature, base64 SPKI key).
function rawToDer(raw) {
  const int = (b) => { let i = 0; while (i < b.length - 1 && b[i] === 0) i++; let v = b.slice(i); if (v[0] & 0x80) v = Uint8Array.from([0, ...v]); return [0x02, v.length, ...v]; };
  const body = [...int(raw.slice(0, 32)), ...int(raw.slice(32))];
  return Uint8Array.from([0x30, body.length, ...body]);
}
const b64of = (u8) => Buffer.from(u8).toString("base64");
async function signer() {
  const pair = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
  const publicKey = b64of(new Uint8Array(await crypto.subtle.exportKey("spki", pair.publicKey)));
  const sign = async (ts, body) => b64of(rawToDer(new Uint8Array(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, pair.privateKey, new TextEncoder().encode(ts + body)))));
  return { publicKey, sign };
}
async function eventPost(s, events, ts = String(Math.floor(NOW / 1000)), signWith = s) {
  const body = JSON.stringify(events);
  return new Request("https://arcforge.au/mail-events", { method: "POST", body, headers: {
    "X-Twilio-Email-Event-Webhook-Signature": await signWith.sign(ts, body), "X-Twilio-Email-Event-Webhook-Timestamp": ts } });
}

test("derToRaw undoes the DER form", () => {
  const raw = Uint8Array.from({ length: 64 }, (_, i) => (i === 0 || i === 32 ? 0x80 : i));
  assert.deepEqual(derToRaw(rawToDer(raw)), raw);
});

test("a signed unsubscribe, spam report or hard bounce stops the address; other events change nothing", async () => {
  const s = await signer();
  const e = { ...env(), SENDGRID_WEBHOOK_KEY: s.publicKey };
  await signedUp(e);
  await signedUp(e, { product: "enterprise", email: "bob@example.com" });
  await signedUp(e, { product: "enterprise", email: "cy@example.com" });
  const res = await handleMailEvents(await eventPost(s, [
    { event: "delivered", email: "cy@example.com" },
    { event: "bounce", type: "blocked", email: "cy@example.com" },
    { event: "group_unsubscribe", email: "ADA@example.com" },
    { event: "spamreport", email: "bob@example.com" }]), e, NOW);
  assert.equal(res.status, 200);
  const rows = e.DB.raw.prepare("SELECT email, stop_reason, stop_synced_at IS NOT NULL AS known FROM notify_requests ORDER BY email").all();
  assert.deepEqual(rows.map((r) => [r.email, r.stop_reason, r.known]), [
    ["ada@example.com", "sendgrid group_unsubscribe", 1], ["bob@example.com", "sendgrid spamreport", 1], ["cy@example.com", null, 0]]);
});

test("the webhook refuses a bad or old signature and a missing key", async () => {
  const s = await signer();
  const other = await signer();
  const e = { ...env(), SENDGRID_WEBHOOK_KEY: s.publicKey };
  await signedUp(e);
  const stop = [{ event: "unsubscribe", email: "ada@example.com" }];
  assert.equal((await handleMailEvents(await eventPost(s, stop, undefined, other), e, NOW)).status, 401);
  assert.equal((await handleMailEvents(await eventPost(s, stop, String(Math.floor(NOW / 1000) - 3600)), e, NOW)).status, 401);
  assert.equal((await handleMailEvents(await eventPost(s, stop), { DB: e.DB }, NOW)).status, 503);
  assert.equal(e.DB.raw.prepare("SELECT COUNT(*) AS n FROM notify_requests WHERE unsubscribed_at IS NOT NULL").get().n, 0);
  const r = await site.fetch(await eventPost(s, stop, String(Math.floor(Date.now() / 1000))), e);
  assert.equal(r.status, 200);
  assert.equal(e.DB.raw.prepare("SELECT COUNT(*) AS n FROM notify_requests WHERE unsubscribed_at IS NOT NULL").get().n, 1);
});

test("/unsubscribe with no link asks for the address; POST stops it and says the same for any address", async () => {
  const e = env();
  await signedUp(e);
  await signedUp(e, { product: "enterprise" });
  let r = await get("/unsubscribe", undefined, e);
  assert.equal(r.status, 200);
  assert.match(await r.text(), /<input type="email" name="email"/);
  const known = await get("/unsubscribe", { method: "POST", body: "email=ADA%40example.com", headers: { "Content-Type": "application/x-www-form-urlencoded", "CF-Connecting-IP": "203.0.113.9" } }, e);
  const unknownAddress = await get("/unsubscribe", { method: "POST", body: "email=nobody%40example.com", headers: { "Content-Type": "application/x-www-form-urlencoded", "CF-Connecting-IP": "203.0.113.9" } }, e);
  assert.equal(known.status, 200);
  assert.equal(await known.text(), await unknownAddress.text());
  const rows = e.DB.raw.prepare("SELECT stop_reason FROM notify_requests WHERE unsubscribed_at IS NOT NULL").all();
  assert.deepEqual(rows.map((x) => x.stop_reason), ["unsubscribe form", "unsubscribe form"]);
  assert.equal((await get("/unsubscribe", { method: "POST", body: "email=nope", headers: { "Content-Type": "application/x-www-form-urlencoded" } }, e)).status, 400);
});

test("the no-link form is rate limited per network", async () => {
  const e = env();
  const send = () => get("/unsubscribe", { method: "POST", body: "email=a%40example.com", headers: { "Content-Type": "application/x-www-form-urlencoded", "CF-Connecting-IP": "203.0.113.10" } }, e);
  for (let i = 0; i < RATE_LIMIT; i++) assert.equal((await send()).status, 200);
  assert.equal((await send()).status, 429);
});

test("optional choices require the current revision, same origin and separate permission per purpose", async () => {
  const e = env();
  const origin = { Origin: "https://arcforge.au" };
  const submit = (path, data, headers = {}) => site.fetch(post("/privacy/" + path, { revision: "2027.1.1", ...data }, { ...origin, ...headers }), e);
  const choice = { analytics: true, marketing: false };
  assert.equal((await submit("choices", choice, { Origin: "https://example.org" })).status, 403);
  assert.equal((await submit("choices", { ...choice, revision: "old" })).status, 400);
  const form = async (headers) => {
    const res = await site.fetch(post("/enquiry", { ...enquiry, source_path: "/pricing?private=1", utm_source: "launch", ref: "https://example.org/" }, { ...origin, ...headers }), e);
    assert.equal(res.status, 200);
    const record = JSON.parse(e.DB.raw.prepare("SELECT payload FROM enquiries ORDER BY rowid DESC LIMIT 1").get().payload);
    assert.equal(record.source_path, "/pricing");
    assert.equal(record.ref, undefined);
    return record.utm_source;
  };
  assert.equal(await form({}), undefined);
  const { id } = await (await submit("choices", choice)).json();
  assert.ok(id);
  assert.equal(await form({ "X-Arc-Choice": id }), undefined);
  assert.equal((await submit("view", { id, path: "/pricing?private=1" })).status, 403);
  assert.equal((await submit("view", { id, path: "/" })).status, 200);
  const changed = { id, analytics: false, marketing: true };
  const next = await (await submit("choices", changed)).json();
  assert.ok(next.id && next.id !== id);
  assert.equal((await submit("choices", changed)).status, 409);
  for (const key of [id, next.id]) await submit("view", { id: key, path: "/" });
  assert.equal(e.DB.raw.prepare("SELECT sum(views) AS n FROM page_totals").get().n, 1);
  const headers = { "X-Arc-Choice": next.id };
  assert.equal(await form(headers), "launch");
  assert.equal(await form({ ...headers, "Sec-GPC": "1" }), undefined);
  const withdrawn = await (await submit("choices", { ...changed, id: next.id }, { "Sec-GPC": "1" })).json();
  assert.equal(withdrawn.marketing, false);
  assert.equal(e.DB.raw.prepare("SELECT count(*) AS n FROM privacy_choices").get().n, 0);
  assert.equal(await form(headers), undefined);
});

test("daily cleanup removes expired choices without another signup or a mail copy", async () => {
  const e = env();
  const jobs = [];
  const run = async () => {
    await site.scheduled({ cron: "17 2 * * *" }, e, { waitUntil: (job) => jobs.push(job) });
    await Promise.all(jobs);
  };
  await run();
  e.DB.raw.prepare("INSERT INTO privacy_choices VALUES ('expired',1,1,0,'old'),('active',1,0,?,'current')").run(Date.now()+86400000);
  await run();
  assert.deepEqual(e.DB.raw.prepare("SELECT id FROM privacy_choices").all().map(row => row.id), ["active"]);
});

test("a signup alert is one email and does not add news", async () => {
  const e = env();
  const data = {...notify, product: "public-signup", source_path: "/access", news:"yes"};
  assert.equal((await site.fetch(post("/notify", {...data, consent: ""}), e)).status,400);
  assert.equal((await site.fetch(post("/notify", data), e)).status,200);
  const row = e.DB.raw.prepare("SELECT * FROM notify_requests").get();
  assert.equal(row.news,0);
  assert.equal(row.product,"public-signup");
  assert.equal(row.consent_version,"public-signup-v1");
  assert.equal(JSON.parse(row.payload).consent_text.notify,"Email me once when public sign-up opens. I can unsubscribe at any time.");
});

test("launch requests sync only to Public Sign-up and only once", async () => {
  const list = "cc02f65b-bab7-4307-aa38-c0aa2efaa0c5";
  const tfvars = readFileSync(new URL("../sendgrid.auto.tfvars", import.meta.url), "utf8");
  assert.ok(tfvars.includes('"public-signup" = "' + list + '"'));
  const e = { ...env(), SENDGRID_API_KEY: "SG.test", SENDGRID_LISTS: JSON.stringify({ "public-signup": list, news: "news" }) };
  await signedUp(e, { product: "public-signup", news: "yes" });
  const sg = fakeSendGrid();
  await syncSendGrid(e, sg.impl);
  await syncSendGrid(e, sg.impl);
  assert.deepEqual(sg.calls.map(c => c.body.list_ids), [[list]]);
});

const requestEarly = (e, fields = {}) => site.fetch(post("/early-access", {
  email: "owner@example.org", _timestamp: String(Date.now() - 5000), ...fields
}, { Origin: "https://arcforge.au" }), e);

test("early access sends one internal message and never subscribes or creates an account", async () => {
  const sent = [];
  const e = { ...env(), EARLY_ACCESS: { send: async m => sent.push(m) } };
  const r = await requestEarly(e, { to: "someone@example.org", news: "yes", consent: "yes" });
  assert.equal(r.status, 200);
  assert.equal(sent.length, 1);
  assert.equal(sent[0].to, "hello@arcforge.au");
  assert.equal(sent[0].replyTo, "owner@example.org");
  assert.equal(sent[0].from, "website@forms.arcforge.au");
  assert.ok(sent[0].text.includes("owner@example.org"));
  assert.equal(e.DB.raw.prepare("SELECT count(*) n FROM enquiries").get().n, 0);
  assert.equal(e.DB.raw.prepare("SELECT count(*) n FROM sqlite_master WHERE name='notify_requests'").get().n, 0);
  await handleNotify(post("/notify", {...notify, product: "public-signup"}), e, NOW);
  assert.equal(sent.length, 1);
  assert.equal(e.DB.raw.prepare("SELECT count(*) n FROM notify_requests").get().n, 1);
});
test("early access rejects invalid requests and reports mail failure", async () => {
  const e = env();
  for (const fields of [{email:"bad"}, {website:"trap"}, {_timestamp:Date.now()}, {email:"a@b.com\\ncc:x@y.net"}])
    assert.equal((await requestEarly(e, fields)).status, 400);
  assert.equal((await requestEarly(e)).status, 503);
  e.EARLY_ACCESS = { send: async () => { throw Error("mail unavailable"); } };
  assert.equal((await requestEarly(e)).status, 503);
});
test("early access observes the per-IP limit", async () => {
  const e = { ...env(), EARLY_ACCESS: { send: async () => {} } };
  for (let i=0; i<RATE_LIMIT; i++) assert.equal((await requestEarly(e)).status, 200);
  assert.equal((await requestEarly(e)).status, 429);
});

test("contact routes a minimal plain-text enquiry to Hello, never setup or tracking data", async () => {
  const sent = [];
  const e = { ...env(), EARLY_ACCESS: { send: async m => sent.push(m) } };
  for (const path of ["/contact", "/message", "/setup"]) {
    const r = await site.fetch(post("/enquiry", { ...enquiry, topic: "Support", source_path: path,
      to: "other@example.org", utm_source: "private", news: "yes" }), e);
    assert.equal(r.status, 200);
  }
  assert.equal(sent.length, 2);
  for (const mail of sent) assert.deepEqual(mail, {
    from: "website@forms.arcforge.au", to: "hello@arcforge.au", replyTo: enquiry.email,
    subject: "Website enquiry | Support", text: "Name: Ada\nEmail: ada@example.com\n\nHello",
  });
  assert.equal(e.DB.raw.prepare("SELECT count(*) n FROM enquiries").get().n, 3);
});
test("contact refuses unsafe reply addresses and reports delivery failure", async () => {
  const e = env();
  const msg = { ...enquiry, source_path: "/contact" };
  assert.equal((await site.fetch(post("/enquiry", { ...msg, email: "one@example.org,other@example.org" }), e)).status, 400);
  assert.equal((await site.fetch(post("/enquiry", msg), e)).status, 503);
  assert.equal(e.DB.raw.prepare("SELECT count(*) n FROM enquiries").get().n, 1);
});
