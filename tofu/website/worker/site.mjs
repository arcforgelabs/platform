// Serves arcforge.au (arcforgelabs/website) from the R2 bucket bound as
// SITE_BUCKET, and takes the two site forms into the D1 database bound as DB.
// It is the docs-site router (tofu/docs-site/worker/router.mjs) with three
// changes, so the site acts as it did on Replit (website prod_server.py):
//
// - Clean URLs: /contact is contact.html, /download is download/index.html.
// - Redirects come from the site's own _redirects file in the bucket, so the
//   website repo keeps them. Files whose name starts with "_" are not served.
// - POST /trial and POST /enquiry store a lead in D1 (a port of the website's
//   form_intake.py, same fields and limits).
// - POST /notify stores a "tell me when it is on sale" request for one product
//   that is not on sale yet, with its consent record. No mail is sent here.
// - /unsubscribe?t=<token> stops all marketing mail to that address: a page
//   with one button (GET) and the one-click POST that mail programs send.
//   /unsubscribe with no link asks for the address and stops it the same way.
// - A timed job copies new rows to Twilio SendGrid lists and our stops to its
//   global unsubscribe list. POST /mail-events takes SendGrid's signed event
//   webhook back: unsubscribes, spam reports and hard bounces stop the address.

const TYPES = {
  html: "text/html; charset=utf-8",
  css: "text/css; charset=utf-8",
  js: "text/javascript; charset=utf-8",
  mjs: "text/javascript; charset=utf-8",
  json: "application/json; charset=utf-8",
  txt: "text/plain; charset=utf-8",
  xml: "application/xml; charset=utf-8",
  svg: "image/svg+xml",
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  gif: "image/gif",
  webp: "image/webp",
  avif: "image/avif",
  ico: "image/x-icon",
  woff2: "font/woff2",
  woff: "font/woff",
  mp4: "video/mp4",
  webm: "video/webm",
  pdf: "application/pdf",
};

const SECURITY_HEADERS = {
  "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "X-Frame-Options": "SAMEORIGIN",
  "Referrer-Policy": "strict-origin-when-cross-origin",
};

// /assets/* may be cached for an hour (as on Replit); pages change on each push.
const ASSET_CACHE = "public, max-age=3600";
const PAGE_CACHE = "public, max-age=300";
const REDIRECTS_TTL_MS = 60 * 1000;

export default {
  // Every 15 minutes while the SendGrid key is set (tofu/website main.tf).
  async scheduled(event, env, ctx) {
    if (event.cron === "17 2 * * *") {
      ctx.waitUntil(ensureSchema(env.DB).then(() =>
        env.DB.prepare("DELETE FROM privacy_choices WHERE expires<=?").bind(Date.now()).run()
      ));
      return;
    }
    ctx.waitUntil(syncSendGrid(env).then((r) => console.log(`SENDGRID_SYNC ${JSON.stringify(r)}`)));
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.protocol === "http:") {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 308);
    }
    if (url.pathname === "/privacy/choices" || url.pathname === "/privacy/view") return privacyRequest(request, env, url.pathname);
    if (url.pathname === "/early-access" && request.method === "POST") return earlyAccess(request, env);
    const form = FORMS_BY_PATH[url.pathname];
    if (form && request.method === "POST") return handleForm(request, env, form);
    if (url.pathname === "/notify" && request.method === "POST") return handleNotify(request, env);
    if (url.pathname === "/unsubscribe") return handleUnsubscribe(request, env, url);
    if (url.pathname === "/mail-events" && request.method === "POST") return handleMailEvents(request, env);
    if (request.method !== "GET" && request.method !== "HEAD") {
      return text(405, "Method not allowed\n", { Allow: "GET, HEAD" });
    }
    if (!env.SITE_BUCKET) return text(503, "Site storage is not bound\n");

    const path = cleanPath(url.pathname);
    if (path === null) return notFound(env, request);

    const redirect = (await redirects(env)).get(path);
    if (redirect) {
      const location = new URL(redirect.to, url);
      location.search = url.search;
      return new Response(null, { status: redirect.status, headers: { ...SECURITY_HEADERS, Location: location.toString() } });
    }

    for (const key of candidates(path)) {
      const object = await read(env, request, key);
      if (object) return objectResponse(request, path, key, object);
    }
    return notFound(env, request);
  },
};

// The URL path, or null when it can never name an object: a bad escape, an
// empty or dot segment, a backslash, or a segment that starts with "_".
export function cleanPath(pathname) {
  let path;
  try {
    path = decodeURIComponent(pathname);
  } catch {
    return null;
  }
  if (!path.startsWith("/") || path.includes("\\") || path.includes("\0")) return null;
  const segments = path.slice(1).split("/");
  for (let i = 0; i < segments.length; i++) {
    const s = segments[i];
    if (s === "." || s === ".." || s.startsWith("_")) return null;
    if (s === "" && i !== segments.length - 1) return null;
  }
  return path;
}

// Same order as prod_server.py: {path}, {path}.html, {path}/index.html.
export function candidates(path) {
  const bare = path.slice(1);
  const trimmed = bare.replace(/\/$/, "");
  const keys = [];
  if (bare && !bare.endsWith("/")) keys.push(bare);
  if (trimmed) keys.push(`${trimmed}.html`);
  keys.push(trimmed ? `${trimmed}/index.html` : "index.html");
  return keys;
}

// "_redirects" lines: "<from> <to> [status]". Exact paths only; # starts a comment.
export function parseRedirects(source) {
  const table = new Map();
  for (const line of source.split("\n")) {
    const words = line.replace(/#.*/, "").trim().split(/\s+/).filter(Boolean);
    if (words.length < 2 || !words[0].startsWith("/")) continue;
    const status = words[2] ? Number(words[2]) : 302;
    if (![301, 302, 307, 308].includes(status)) continue;
    table.set(words[0], { to: words[1], status });
  }
  return table;
}

// Read again at most once a minute in each Worker copy, so a site push
// changes the redirects without a Worker deploy.
const redirectCache = new WeakMap();
async function redirects(env) {
  const now = Date.now();
  const cached = redirectCache.get(env.SITE_BUCKET);
  if (cached && now - cached.at < REDIRECTS_TTL_MS) return cached.table;
  const object = await env.SITE_BUCKET.get("_redirects");
  const table = object ? parseRedirects(await object.text()) : new Map();
  redirectCache.set(env.SITE_BUCKET, { at: now, table });
  return table;
}

function contentType(key) {
  const dot = key.lastIndexOf(".");
  const ext = dot === -1 ? "" : key.slice(dot + 1).toLowerCase();
  return TYPES[ext] || "application/octet-stream";
}

async function read(env, request, key) {
  if (request.method === "HEAD") return env.SITE_BUCKET.head(key);
  return env.SITE_BUCKET.get(key, { onlyIf: request.headers });
}

function objectResponse(request, path, key, object, status = 200) {
  const headers = new Headers(SECURITY_HEADERS);
  headers.set("Content-Type", contentType(key));
  headers.set("Cache-Control", path.startsWith("/assets/") ? ASSET_CACHE : PAGE_CACHE);
  if (object.httpEtag) headers.set("ETag", object.httpEtag);
  if (object.size !== undefined) headers.set("Content-Length", String(object.size));
  // R2 leaves out the body when the request's If-None-Match already matches.
  if (request.method === "GET" && status === 200 && !("body" in object)) {
    headers.delete("Content-Length");
    return new Response(null, { status: 304, headers });
  }
  return new Response(request.method === "HEAD" ? null : object.body, { status, headers });
}

async function notFound(env, request) {
  const page = env.SITE_BUCKET && await (request.method === "HEAD"
    ? env.SITE_BUCKET.head("404.html")
    : env.SITE_BUCKET.get("404.html"));
  if (page) {
    const response = objectResponse(request, "/404.html", "404.html", page, 404);
    response.headers.set("Cache-Control", "no-store");
    return response;
  }
  return text(404, "Not found\n");
}

function text(status, body, extra = {}) {
  return new Response(body, {
    status,
    headers: { ...SECURITY_HEADERS, "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", ...extra },
  });
}

// ---- Forms: a port of the website's form_intake.py -------------------------

export const MAX_BODY_BYTES = 20 * 1024;
export const MIN_FILL_SECONDS = 3;
export const RATE_LIMIT = 5;
export const RATE_WINDOW_SECONDS = 3600;

const TRACKING_FIELDS = { source_path: 300, utm_source: 100, utm_medium: 100, utm_campaign: 100, ref: 100 };

export const TRIAL = {
  name: "trial",
  log_tag: "TRIAL_REQUEST",
  table: "trial_requests",
  text_fields: {
    name: 120, email: 200, business: 200, staff: 20, job: 2000,
    it_owner: 60, budget: 60, alternative: 60, ...TRACKING_FIELDS,
  },
  required: ["name", "email", "business", "staff", "job", "it_owner", "budget"],
  columns: ["email", "business"],
  list_field: "systems",
};

export const ENQUIRY = {
  name: "enquiry",
  log_tag: "ENQUIRY",
  table: "enquiries",
  text_fields: {
    name: 120, email: 200, topic: 40, message: 5000, offer: 60, package: 100,
    subject: 200, phone: 40, business: 200, staff: 20, budget: 60, ...TRACKING_FIELDS,
  },
  required: ["name", "email", "message"],
  columns: ["email", "topic"],
  list_field: null,
};

export const FORMS_BY_PATH = { "/trial": TRIAL, "/enquiry": ENQUIRY };

// The lead tables, made on first use. Same shape as the Replit PostgreSQL
// tables, in SQLite types. form_hits keeps one row per accepted send for one
// hour, for the rate limit that every Worker copy shares.
// These first-party preferences are separate from email and console agreements.
// The browser holds a random receipt in local storage. Each edit retires the old ID.
const CHOICE_SCHEMA = [
  "CREATE TABLE IF NOT EXISTS privacy_choices (id TEXT PRIMARY KEY, analytics INTEGER NOT NULL, marketing INTEGER NOT NULL, expires INTEGER NOT NULL, revision TEXT NOT NULL)",
  "CREATE INDEX IF NOT EXISTS choice_expiry ON privacy_choices(expires)",
  "CREATE TABLE IF NOT EXISTS page_totals (day TEXT NOT NULL, path TEXT NOT NULL, views INTEGER NOT NULL, PRIMARY KEY(day,path))",
];
const REVISION = "2027.1.1";
const paths = new Set(["/", "/access", "/pricing", "/message", "/setup", "/legal", "/privacy", "/terms", "/legal/choices"]);
const protectedChoice = (request) => request.headers.get("Sec-GPC") === "1";

async function privacyRequest(request, env, path) {
  if (request.method !== "POST" || request.headers.get("Origin") !== new URL(request.url).origin ||
      request.headers.get("Content-Type") !== "application/json") return json(403, { ok: false });
  if (Number(request.headers.get("Content-Length")) > 1024) return json(413, { ok: false });
  const raw = await request.text();
  const data = raw.length <= 1024 ? (() => { try { return JSON.parse(raw); } catch { return null; } })() : null;
  if (!data || data.revision !== REVISION || (data.id !== undefined && (typeof data.id !== "string" || !TOKEN.test(data.id)))) return json(400, { ok: false });
  const now = Date.now();
  const db = env.DB;
  try {
    if (path === "/privacy/view") {
      if (protectedChoice(request) || !paths.has(data.path) || !data.id) return json(403, { ok: false });
      await db.prepare(`INSERT INTO page_totals(day,path,views)
        SELECT date('now'), ?, 1 WHERE EXISTS (SELECT 1 FROM privacy_choices WHERE id=? AND analytics=1 AND expires>? AND revision=?)
        ON CONFLICT(day,path) DO UPDATE SET views=views+1`).bind(data.path, data.id, now, REVISION).run();
      return json(200, { ok: true });
    }
    if (typeof data.analytics !== "boolean" || typeof data.marketing !== "boolean") return json(400, { ok: false });
    const analytics = !protectedChoice(request) && data.analytics;
    const marketing = !protectedChoice(request) && data.marketing;
    await ensureSchema(db);
    if (!data.id) await checkRate(db, { name: "choices" }, request.headers.get("CF-Connecting-IP") || "", Math.floor(now / 1000));
    if (!analytics && !marketing) {
      if (data.id) await db.prepare("DELETE FROM privacy_choices WHERE id=?").bind(data.id).run();
      return json(200, { analytics, marketing, expires: now + 180 * 86400000, revision: REVISION });
    }
    const id = newToken();
    const expires = now + 180 * 86400000;
    const sql = data.id
      ? "UPDATE privacy_choices SET id=?,analytics=?,marketing=?,expires=?,revision=? WHERE id=? RETURNING id"
      : "INSERT INTO privacy_choices(id,analytics,marketing,expires,revision) VALUES (?,?,?,?,?) RETURNING id";
    const row = await db.prepare(sql).bind(id, +analytics, +marketing, expires, REVISION, ...(data.id ? [data.id] : [])).first();
    if (!row) return json(409, { ok: false });
    return json(200, { id, analytics, marketing, expires, revision: REVISION });
  } catch (error) {
    return json(error instanceof FormError ? error.status : 503, { ok: false });
  }
}

async function filterAttribution(request, db, record) {
  // Never retain a query string, click identifier, arbitrary referrer or URL.
  if (record.source_path) {
    const path = record.source_path.split(/[?#]/)[0];
    record.source_path = paths.has(path) ? path : "";
  }
  const id = request.headers.get("X-Arc-Choice");
  let allowed = false;
  if (id && TOKEN.test(id) && !protectedChoice(request) && request.headers.get("Origin") === new URL(request.url).origin) {
    try {
      allowed = !!await db.prepare("SELECT 1 FROM privacy_choices WHERE id=? AND marketing=1 AND expires>? AND revision=?")
        .bind(id, Date.now(), REVISION).first();
    } catch { /* Optional attribution must not prevent a form submission. */ }
  }
  for (const key of ["utm_source", "utm_medium", "utm_campaign", "ref"]) {
    if (!allowed || !/^[A-Za-z0-9_-]{1,64}$/.test(record[key])) delete record[key];
  }
}

export const SCHEMA = [
  ...CHOICE_SCHEMA,
  `CREATE TABLE IF NOT EXISTS trial_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    email TEXT NOT NULL, business TEXT NOT NULL, payload TEXT NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS enquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    email TEXT NOT NULL, topic TEXT NOT NULL, payload TEXT NOT NULL)`,
  "CREATE TABLE IF NOT EXISTS form_hits (form TEXT NOT NULL, client_ip TEXT NOT NULL, at INTEGER NOT NULL)",
  "CREATE INDEX IF NOT EXISTS form_hits_lookup ON form_hits (form, client_ip, at)",
];

export class FormError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

// Python slices by code point; Array.from does the same for JavaScript strings.
function cut(value, limit) {
  return Array.from(value).slice(0, limit).join("");
}

function str(value) {
  return value === undefined || value === null ? "" : String(value);
}

export function parseBody(raw, contentType, listField) {
  if ((contentType || "").includes("application/json")) {
    let data;
    try {
      data = JSON.parse(raw || "{}");
    } catch {
      throw new FormError(400, "Unreadable form data.");
    }
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new FormError(400, "Expected a JSON object.");
    return data;
  }
  const form = new URLSearchParams(raw);
  const data = {};
  for (const key of new Set(form.keys())) {
    if (key !== listField) data[key] = form.get(key);
  }
  if (listField) data[listField] = form.getAll(listField);
  return data;
}

export function isSpam(data, nowMs) {
  if (str(data.website).trim()) return true;
  const stamp = str(data._timestamp);
  const startedMs = /^\s*[+-]?\d+\s*$/.test(stamp) ? parseInt(stamp, 10) : 0;
  return Boolean(startedMs) && (nowMs - startedMs) / 1000 < MIN_FILL_SECONDS;
}

// The record to store, or null for spam. Throws FormError for a bad send.
export function clean(spec, data, nowMs) {
  if (isSpam(data, nowMs)) return null;
  const record = {};
  for (const [key, limit] of Object.entries(spec.text_fields)) record[key] = cut(str(data[key]).trim(), limit);
  if (spec.list_field) {
    let items = data[spec.list_field] ?? [];
    if (!Array.isArray(items)) items = [items];
    record[spec.list_field] = items.map((item) => str(item).trim()).filter(Boolean).map((item) => cut(item, 40)).slice(0, 12);
  }
  const missing = spec.required.filter((key) => !record[key]);
  if (missing.length) throw new FormError(400, "Missing: " + missing.join(", "));
  const email = record.email;
  if (!email.includes("@") || !email.split("@").pop().includes(".")) throw new FormError(400, "Invalid email.");
  return record;
}

function json(status, payload) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { ...SECURITY_HEADERS, "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
}

// Once for each Worker copy and database; a failure tries again next time.
const schemaReady = new WeakMap();
function ensureSchema(db) {
  if (!schemaReady.has(db)) {
    schemaReady.set(db, db.batch(SCHEMA.map((sql) => db.prepare(sql))).catch((error) => {
      schemaReady.delete(db);
      throw error;
    }));
  }
  return schemaReady.get(db);
}

async function checkRate(db, spec, clientIp, nowS) {
  const since = nowS - RATE_WINDOW_SECONDS;
  const row = await db
    .prepare("SELECT COUNT(*) AS n FROM form_hits WHERE form = ? AND client_ip = ? AND at > ?")
    .bind(spec.name, clientIp, since)
    .first();
  if (row && row.n >= RATE_LIMIT) throw new FormError(429, "Too many requests.");
  await db.batch([
    db.prepare("INSERT INTO form_hits (form, client_ip, at) VALUES (?, ?, ?)").bind(spec.name, clientIp, nowS),
    db.prepare("DELETE FROM form_hits WHERE at <= ?").bind(since),
  ]);
}

async function store(db, spec, record, clientIp, userAgent) {
  const entry = { ...record, client_ip: clientIp, user_agent: userAgent.slice(0, 300) };
  const marks = spec.columns.map(() => "?").join(", ");
  // Table and column names come from the form specs, never from input.
  const result = await db
    .prepare(`INSERT INTO ${spec.table} (${spec.columns.join(", ")}, payload) VALUES (${marks}, ?)`)
    .bind(...spec.columns.map((c) => record[c]), JSON.stringify(entry))
    .run();
  // The log line names the lead but holds no personal data; the lead is in D1.
  console.log(`${spec.log_tag} ${JSON.stringify({ id: result.meta?.last_row_id ?? null })}`);
}

export async function handleForm(request, env, spec, nowMs = Date.now()) {
  const declared = Number(request.headers.get("Content-Length") || 0);
  if (declared > MAX_BODY_BYTES) return json(413, { detail: "Too large." });
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) return json(413, { detail: "Too large." });
  try {
    const data = parseBody(raw, request.headers.get("Content-Type") || "", spec.list_field);
    const record = clean(spec, data, nowMs);
    if (!record) return json(200, { ok: true });
    if (!env.DB) throw new Error("lead database is not bound");
    await ensureSchema(env.DB);
    const clientIp = request.headers.get("CF-Connecting-IP") || "";
    await checkRate(env.DB, spec, clientIp, Math.floor(nowMs / 1000));
    const contact = spec === ENQUIRY && ["/contact", "/message"].includes(record.source_path.split(/[?#]/)[0].replace(/(?:\.html|\/)$/, ""));
    if (contact && !validReplyAddress(record.email)) return json(400, { ok: false });
    await filterAttribution(request, env.DB, record);
    await store(env.DB, spec, record, clientIp, request.headers.get("User-Agent") || "");
    if (contact) {
      const topic = ["Sales", "Support"].includes(record.topic) ? record.topic : "Other";
      try {
        await sendToHello(env, record.email, "Website enquiry | " + topic,
          "Name: " + record.name + "\nEmail: " + record.email + "\n\n" + record.message);
      } catch {
        // D1 holds the enquiry. Do not log the sender, message or provider response.
        console.error("Website enquiry stored but inbox delivery failed");
        return json(503, { ok: false });
      }
    }
  } catch (error) {
    if (error instanceof FormError) return json(error.status, { detail: error.message });
    console.error(`form ${spec.name}: ${error && error.message}`);
    // No copy of the lead is kept elsewhere, so ask the visitor to try again.
    return json(503, { detail: "Please try again in a minute." });
  }
  return json(200, { ok: true });
}

function validReplyAddress(email) {
  return email.length <= 200 && /^[a-z0-9.!#$%&'*+/=?^_{}|~-]+@[a-z0-9.-]+\.[a-z]{2,}$/i.test(email) &&
    !/[\r\n]/.test(email);
}

function sendToHello(env, replyTo, subject, text) {
  return env.EARLY_ACCESS.send({
    from: "website@forms.arcforge.au",
    to: "hello@arcforge.au",
    replyTo, subject, text,
  });
}

// Invitation requests only go to the team. Never add the sender to a list.
async function earlyAccess(request, env) {
  if (request.headers.get("Origin") !== new URL(request.url).origin ||
      request.headers.get("Content-Type") !== "application/json") return json(403, { ok: false });
  if (Number(request.headers.get("Content-Length")) > 1024) return json(413, { ok: false });
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > 1024) return json(413, { ok: false });
  let data;
  try { data = JSON.parse(raw); } catch { return json(400, { ok: false }); }
  const email = typeof data?.email === "string" ? data.email.trim() : "";
  if (!validReplyAddress(email) || !Number(data._timestamp) || isSpam(data, Date.now())) {
    return json(400, { ok: false });
  }
  try {
    await ensureSchema(env.DB);
    await checkRate(env.DB, { name: "early-access" }, request.headers.get("CF-Connecting-IP") || "", Math.floor(Date.now() / 1000));
    await sendToHello(env, email, "Arc Forge | Early access request",
      "Please review this request for early access to Arc Forge.\n\nEmail: " + email);
    return json(200, { ok: true });
  } catch (error) {
    return json(error instanceof FormError ? error.status : 503, { ok: false });
  }
}

// ---- Notify me: "tell me when it is on sale" -------------------------------
//
// A product that is shown but not on sale yet has a "Notify me" button. The
// send stores one row for each address and product. The row is the consent
// record the Spam Act 2003 asks the sender to keep: what the person agreed to
// (the wording version), when, from which page and address. Sending mail is a
// later step (a marketing mail supplier reads these rows); nothing here sends.

// Products that can take a notify request: the catalogue/boxes.json keys
// plus the offers that have no catalogue row yet: the website plans Starter,
// Standard and Pro (16 Nov 2026), the bring-your-own-box offers Free and
// Your cloud ("own-cloud", 17 Nov 2026), and enterprise. These extra keys are
// notify-only: they have no catalogue row, so the order runner cannot build
// them. A test keeps this list and
// the catalogue the same. A product on sale keeps its key, so an old request
// still names it.
export const NOTIFY_PRODUCTS = ["personal", "team-server", "starter", "standard", "pro", "free", "own-cloud", "enterprise"];

// The words beside the form. Change the text and the version together: each
// row keeps the version the person saw.
export const CONSENT = {
  version: "notify-2026-11-16",
  notify: "Email me once when this is on sale. I can unsubscribe at any time.",
  news: "Also email me Arc Forge news and offers, at most once a month.",
};

const OPENING_NOTICE = {
  version: "public-signup-v1",
  notify: "Email me once when public sign-up opens. I can unsubscribe at any time.",
};

export const NOTIFY = {
  name: "notify",
  text_fields: { email: 200, product: 40, ...TRACKING_FIELDS },
};

export const NOTIFY_SCHEMA = [
  `CREATE TABLE IF NOT EXISTS notify_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    email TEXT NOT NULL, product TEXT NOT NULL,
    news INTEGER NOT NULL DEFAULT 0,
    consent_version TEXT NOT NULL,
    unsubscribed_at TEXT,
    stop_reason TEXT,
    synced_at TEXT,
    stop_synced_at TEXT,
    unsubscribe_token TEXT NOT NULL UNIQUE,
    payload TEXT NOT NULL,
    UNIQUE (email, product))`,
];

function yes(value) {
  return ["yes", "on", "true", "1"].includes(str(value).trim().toLowerCase());
}

// The record to store, or null for spam. Throws FormError for a bad send.
export function cleanNotify(data, nowMs) {
  if (isSpam(data, nowMs)) return null;
  const record = {};
  for (const [key, limit] of Object.entries(NOTIFY.text_fields)) record[key] = cut(str(data[key]).trim(), limit);
  record.email = record.email.toLowerCase();
  if (!record.email) throw new FormError(400, "Missing: email");
  if (!record.email.includes("@") || !record.email.split("@").pop().includes(".")) throw new FormError(400, "Invalid email.");
  if (record.product !== "public-signup" && !NOTIFY_PRODUCTS.includes(record.product)) throw new FormError(400, "Unknown product.");
  // The person must tick the notify box: a send with no tick is not consent.
  if (!yes(data.consent)) throw new FormError(400, "Tick the box to agree to the email.");
  record.news = record.product !== "public-signup" && yes(data.news) ? 1 : 0;
  return record;
}

const notifyReady = new WeakMap();
function ensureNotifySchema(db) {
  if (!notifyReady.has(db)) {
    notifyReady.set(db, db.batch([...SCHEMA, ...NOTIFY_SCHEMA].map((sql) => db.prepare(sql))).catch((error) => {
      notifyReady.delete(db);
      throw error;
    }));
  }
  return notifyReady.get(db);
}

export async function handleNotify(request, env, nowMs = Date.now()) {
  const declared = Number(request.headers.get("Content-Length") || 0);
  if (declared > MAX_BODY_BYTES) return json(413, { detail: "Too large." });
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) return json(413, { detail: "Too large." });
  try {
    const record = cleanNotify(parseBody(raw, request.headers.get("Content-Type") || "", null), nowMs);
    if (!record) return json(200, { ok: true });
    if (!env.DB) throw new Error("lead database is not bound");
    await ensureNotifySchema(env.DB);
    const clientIp = request.headers.get("CF-Connecting-IP") || "";
    await checkRate(env.DB, NOTIFY, clientIp, Math.floor(nowMs / 1000));
    const userAgent = (request.headers.get("User-Agent") || "").slice(0, 300);
    await filterAttribution(request, env.DB, record);
    const consent = record.product === "public-signup" ? OPENING_NOTICE : CONSENT;
    const entry = { ...record, consent_text: consent, client_ip: clientIp, user_agent: userAgent };
    // Never clear a stop from a signup form, even for a different product.
    // Keep the previous news evidence when only the product box was ticked.
    const result = await env.DB
      .prepare(`INSERT INTO notify_requests (email, product, news, consent_version, unsubscribe_token, payload)
        SELECT ?, ?, ?, ?, ?, ? WHERE NOT EXISTS
          (SELECT 1 FROM notify_requests WHERE email=? AND unsubscribed_at IS NOT NULL)
        ON CONFLICT (email, product) DO UPDATE SET
          news = MAX(news, excluded.news), consent_version = excluded.consent_version,
          payload = CASE WHEN news=1 AND excluded.news=0 THEN payload ELSE excluded.payload END,
          updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
        WHERE unsubscribed_at IS NULL`)
      .bind(record.email, record.product, record.news, consent.version, newToken(), JSON.stringify(entry), record.email)
      .run();
    console.log(`NOTIFY_REQUEST ${JSON.stringify({ id: result.meta?.last_row_id ?? null, product: record.product })}`);
  } catch (error) {
    if (error instanceof FormError) return json(error.status, { detail: error.message });
    console.error(`form notify: ${error && error.message}`);
    return json(503, { detail: "Please try again in a minute." });
  }
  return json(200, { ok: true });
}

// ---- Unsubscribe -------------------------------------------------------------
//
// Each row has a random token; the sender puts /unsubscribe?t=<token> in each
// mail, as a link and as the List-Unsubscribe header (RFC 8058 one-click).
// GET only shows a page with one button, because mail scanners open links.
// POST stops all marketing mail to that address, for every offer, at once.
// The Spam Act 2003 allows five working days; this takes none.

const TOKEN = /^[A-Za-z0-9_-]{43}$/;

export function newToken() {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function page(status, title, body) {
  const html = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex"><title>${title}</title><style>body{font:16px/1.5 system-ui,sans-serif;max-width:32rem;margin:4rem auto;padding:0 1rem}button{font:inherit;padding:.6rem 1.2rem;cursor:pointer}</style></head><body><h1>${title}</h1>${body}</body></html>`;
  return new Response(html, {
    status,
    headers: { ...SECURITY_HEADERS, "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'" },
  });
}

export async function handleUnsubscribe(request, env, url = new URL(request.url)) {
  if (request.method !== "GET" && request.method !== "POST") return text(405, "Method not allowed\n", { Allow: "GET, POST" });
  // No link: the person types the address (a bookmark, a footer, a reviewer).
  if (!url.searchParams.has("t")) return handleUnsubscribeByEmail(request, env);
  const token = url.searchParams.get("t") || "";
  const unknown = () => page(404, "Link not found", "<p>This unsubscribe link is not known. Reply to any of our mails and we will stop them.</p>");
  if (!TOKEN.test(token)) return unknown();
  try {
    if (!env.DB) throw new Error("lead database is not bound");
    await ensureNotifySchema(env.DB);
    const row = await env.DB.prepare("SELECT email FROM notify_requests WHERE unsubscribe_token = ?").bind(token).first();
    if (!row) return unknown();
    if (request.method === "GET") {
      return page(200, "Unsubscribe", `<p>Stop all marketing mail from Arc Forge to this address?</p><form method="post" action="/unsubscribe?t=${token}"><button type="submit">Unsubscribe</button></form>`);
    }
    // One address, every offer: a stop is never for one list only.
    const result = await env.DB
      .prepare("UPDATE notify_requests SET unsubscribed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), stop_reason = 'unsubscribe page', stop_synced_at = NULL, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE email = ? AND unsubscribed_at IS NULL")
      .bind(row.email)
      .run();
    console.log(`NOTIFY_UNSUBSCRIBE ${JSON.stringify({ rows: result.meta?.changes ?? null })}`);
    return page(200, "You are unsubscribed", "<p>We will send no more marketing mail to this address.</p>");
  } catch (error) {
    console.error(`unsubscribe: ${error && error.message}`);
    return page(503, "Please try again", "<p>We could not record this just now. Please try again in a minute.</p>");
  }
}

// /unsubscribe with no link: a form that takes the address. The answer is the
// same whether or not the address is on the list, so the page tells nobody who
// signed up. A stop is the safe direction, so no confirmation mail is needed;
// the rate limit keeps one sender from stopping many addresses.
export const UNSUBSCRIBE = { name: "unsubscribe" };
const ASK_EMAIL = `<p>Type your email address. We stop all Arc Forge news and offer mail to it.</p><form method="post" action="/unsubscribe"><p><label>Email address<br><input type="email" name="email" required maxlength="200" autocomplete="email" style="font:inherit;width:100%;padding:.5rem;box-sizing:border-box"></label></p><button type="submit">Unsubscribe</button></form><p>Sign-in and account mail (password reset, account set-up) is not marketing mail. It still comes when you ask for it.</p>`;

export async function handleUnsubscribeByEmail(request, env, nowMs = Date.now()) {
  if (request.method === "GET") return page(200, "Unsubscribe", ASK_EMAIL);
  const declared = Number(request.headers.get("Content-Length") || 0);
  if (declared > MAX_BODY_BYTES) return page(413, "Too large", "<p>The form was too large.</p>");
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > MAX_BODY_BYTES) return page(413, "Too large", "<p>The form was too large.</p>");
  const email = cut(str(parseBody(raw, "application/x-www-form-urlencoded", null).email).trim().toLowerCase(), 200);
  if (!email.includes("@") || !email.split("@").pop().includes(".")) return page(400, "Unsubscribe", "<p>That is not an email address.</p>" + ASK_EMAIL);
  try {
    if (!env.DB) throw new Error("lead database is not bound");
    await ensureNotifySchema(env.DB);
    await checkRate(env.DB, UNSUBSCRIBE, request.headers.get("CF-Connecting-IP") || "", Math.floor(nowMs / 1000));
    const result = await env.DB
      .prepare("UPDATE notify_requests SET unsubscribed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), stop_reason = 'unsubscribe form', stop_synced_at = NULL, updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE email = ? AND unsubscribed_at IS NULL")
      .bind(email)
      .run();
    console.log(`NOTIFY_UNSUBSCRIBE ${JSON.stringify({ rows: result.meta?.changes ?? null, form: true })}`);
    return page(200, "You are unsubscribed", "<p>If this address is on our list, we will send it no more marketing mail.</p>");
  } catch (error) {
    if (error instanceof FormError) return page(error.status, "Please try later", "<p>Too many tries from this network. Please try again in an hour, or reply to any of our mails.</p>");
    console.error(`unsubscribe form: ${error && error.message}`);
    return page(503, "Please try again", "<p>We could not record this just now. Please try again in a minute.</p>");
  }
}

// ---- Twilio SendGrid: copy job and signed event webhook ----------------------
//
// The waiting list stays the master. SendGrid gets only the address and the
// list names. The key (env.SENDGRID_API_KEY) may write contacts and
// suppressions; it cannot send mail. env.SENDGRID_LISTS is JSON: product or
// "news" -> SendGrid list id. Nothing runs while either is missing.

const SENDGRID_API = "https://api.sendgrid.com";
export const SYNC_BATCH = 500;
// Event kinds that stop all marketing mail to the address.
export const STOP_EVENTS = new Set(["unsubscribe", "group_unsubscribe", "spamreport", "bounce"]);
export const EVENT_MAX_AGE_SECONDS = 600;

// Products whose one on-sale email has gone out (README, Marketing mail). The
// consent says "Email me once", so a later sign-up for such a product never
// joins its product list again; a ticked news box still adds it to News.
function sentProducts(env) {
  try {
    const parsed = JSON.parse(env.SENDGRID_SENT || "[]");
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function lists(env) {
  try {
    const parsed = JSON.parse(env.SENDGRID_LISTS || "");
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

async function sendgrid(env, fetchImpl, method, path, body) {
  const response = await fetchImpl(SENDGRID_API + path, {
    method,
    headers: { Authorization: `Bearer ${env.SENDGRID_API_KEY}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (response.status >= 300) throw new Error(`SendGrid ${method} ${path}: ${response.status}`);
}

export async function syncSendGrid(env, fetchImpl = fetch) {
  const map = lists(env);
  if (!env.SENDGRID_API_KEY || !map || !env.DB) return { skipped: true };
  await ensureNotifySchema(env.DB);
  const sent = sentProducts(env);
  const out = { added: 0, stopped: 0, no_list: 0, closed: 0 };

  // New or changed rows, grouped by list. A row whose product has no list yet
  // waits for the next run.
  const rows = (await env.DB
    .prepare("SELECT id, email, product, news FROM notify_requests WHERE unsubscribed_at IS NULL AND (synced_at IS NULL OR synced_at < updated_at) ORDER BY id LIMIT ?")
    .bind(SYNC_BATCH).all()).results || [];
  const groups = new Map();
  const done = [];
  let nothing = 0; // rows marked as copied that join no list
  for (const row of rows) {
    if (!map[row.product]) { out.no_list++; continue; }
    const closed = sent.includes(row.product);
    if (closed) out.closed++;
    const ids = [closed ? null : map[row.product], row.news ? map.news : null].filter(Boolean);
    if (!ids.length) { done.push(row.id); nothing++; continue; }
    const key = ids.join(",");
    if (!groups.has(key)) groups.set(key, { list_ids: ids, emails: [] });
    groups.get(key).emails.push(row.email);
    done.push(row.id);
  }
  for (const g of groups.values()) {
    await sendgrid(env, fetchImpl, "PUT", "/v3/marketing/contacts", { list_ids: g.list_ids, contacts: g.emails.map((email) => ({ email })) });
  }
  if (done.length) {
    await env.DB.prepare(`UPDATE notify_requests SET synced_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE id IN (${done.map(() => "?").join(",")})`).bind(...done).run();
    out.added = done.length - nothing;
  }

  // Stops made on our own page: SendGrid must never send to them again.
  const stops = (await env.DB
    .prepare("SELECT DISTINCT email FROM notify_requests WHERE unsubscribed_at IS NOT NULL AND stop_synced_at IS NULL LIMIT ?")
    .bind(SYNC_BATCH).all()).results || [];
  if (stops.length) {
    const emails = stops.map((r) => r.email);
    await sendgrid(env, fetchImpl, "POST", "/v3/asm/suppressions/global", { recipient_emails: emails });
    await env.DB.prepare(`UPDATE notify_requests SET stop_synced_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE email IN (${emails.map(() => "?").join(",")})`).bind(...emails).run();
    out.stopped = emails.length;
  }
  return out;
}

// SendGrid signs with ECDSA P-256 and sends the signature as DER; Web Crypto
// takes the raw 64-byte r || s form.
export function derToRaw(der) {
  if (der[0] !== 0x30) throw new Error("not a DER sequence");
  let i = 2;
  if (der[1] & 0x80) i = 2 + (der[1] & 0x7f);
  const part = () => {
    if (der[i] !== 0x02) throw new Error("not a DER integer");
    const len = der[i + 1];
    let v = der.slice(i + 2, i + 2 + len);
    i += 2 + len;
    while (v.length > 32 && v[0] === 0) v = v.slice(1);
    if (v.length > 32) throw new Error("integer too long");
    const out = new Uint8Array(32);
    out.set(v, 32 - v.length);
    return out;
  };
  const r = part(), s2 = part();
  const raw = new Uint8Array(64);
  raw.set(r, 0);
  raw.set(s2, 32);
  return raw;
}

function b64(text) {
  return Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
}

export async function verifyEvent(publicKeyB64, signatureB64, timestamp, body) {
  try {
    const key = await crypto.subtle.importKey("spki", b64(publicKeyB64), { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]);
    const data = new TextEncoder().encode(timestamp + body);
    return await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, key, derToRaw(b64(signatureB64)), data);
  } catch {
    return false;
  }
}

export async function handleMailEvents(request, env, nowMs = Date.now()) {
  if (!env.SENDGRID_WEBHOOK_KEY) return json(503, { detail: "Not set up." });
  const raw = await request.text();
  if (new TextEncoder().encode(raw).length > 1024 * 1024) return json(413, { detail: "Too large." });
  const signature = request.headers.get("X-Twilio-Email-Event-Webhook-Signature") || "";
  const timestamp = request.headers.get("X-Twilio-Email-Event-Webhook-Timestamp") || "";
  if (!/^\d{1,12}$/.test(timestamp) || Math.abs(nowMs / 1000 - Number(timestamp)) > EVENT_MAX_AGE_SECONDS) return json(401, { detail: "Bad signature." });
  if (!(await verifyEvent(env.SENDGRID_WEBHOOK_KEY, signature, timestamp, raw))) return json(401, { detail: "Bad signature." });
  let events;
  try {
    events = JSON.parse(raw);
  } catch {
    return json(400, { detail: "Unreadable events." });
  }
  if (!Array.isArray(events)) return json(400, { detail: "Expected a list." });
  const stops = events
    .filter((e) => e && STOP_EVENTS.has(e.event) && typeof e.email === "string" && (e.event !== "bounce" || e.type !== "blocked"))
    .map((e) => ({ email: e.email.trim().toLowerCase().slice(0, 200), reason: e.event }));
  if (!stops.length) return json(200, { ok: true });
  try {
    if (!env.DB) throw new Error("lead database is not bound");
    await ensureNotifySchema(env.DB);
    // SendGrid already knows these stops, so they are marked as copied.
    await env.DB.batch(stops.map((s) => env.DB
      .prepare("UPDATE notify_requests SET unsubscribed_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), stop_reason = ?, stop_synced_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now') WHERE email = ? AND unsubscribed_at IS NULL")
      .bind(`sendgrid ${s.reason}`, s.email)));
    console.log(`SENDGRID_STOPS ${JSON.stringify({ count: stops.length })}`);
  } catch (error) {
    console.error(`mail events: ${error && error.message}`);
    // A 5xx makes SendGrid send the batch again later.
    return json(503, { detail: "Try again." });
  }
  return json(200, { ok: true });
}
