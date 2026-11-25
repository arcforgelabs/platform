import { createHmac, timingSafeEqual } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";

/** HubSpot object type ids the follow-up reads: calls and notes. */
export const WATCHED_TYPES: Record<string, "call" | "note"> = { "0-48": "call", "0-46": "note" };
const LEGACY_TYPES: Record<string, "call" | "note"> = { call: "call", calls: "call", note: "note", notes: "note" };
export const WEBHOOK_PATH = "/hubspot/webhook";
const MAX_BODY = 512 * 1024;
const MAX_AGE_MS = 5 * 60 * 1000;

export type WebhookEvent = { eventId?: number | string; portalId?: number | string; objectId?: number | string; objectTypeId?: string; subscriptionType?: string; propertyName?: string; occurredAt?: number };
export type WatchedChange = { kind: "call" | "note"; objectId: string; portalId?: string; reasons: string[] };

/** The events the app subscribes to; webhook.wakeOn picks which of them wake the agent. */
export const WAKE_EVENTS = ["call.hs_call_summary", "note.creation", "call.creation", "call.hs_call_body", "call.hs_call_has_transcript"] as const;
/** Without webhook.wakeOn: HubSpot's AI call summary and new notes (Samuel, 25 Nov 2026). */
export const DEFAULT_WAKE_ON: readonly string[] = ["call.hs_call_summary", "note.creation"];

/** The wake name of one event: kind, then the changed property or the event kind (call.hs_call_summary, note.creation). */
export function wakeName(kind: "call" | "note", event: WebhookEvent): string {
  return `${kind}.${event.propertyName || String(event.subscriptionType ?? "").split(".").pop() || "change"}`;
}

/** HubSpot signature v3: base64 HMAC-SHA256 of method + URI + body + timestamp, keyed by the app's client secret. */
export function signatureV3(secret: string, method: string, uri: string, body: string, timestamp: string): string {
  return createHmac("sha256", secret).update(`${method}${uri}${body}${timestamp}`, "utf8").digest("base64");
}

export function verifySignatureV3(input: { secret: string; method: string; uri: string; body: string; timestamp?: string; signature?: string; now?: number }): boolean {
  const { secret, timestamp, signature } = input;
  if (!secret || !timestamp || !signature || !/^\d{10,16}$/.test(timestamp)) return false;
  if (Math.abs((input.now ?? Date.now()) - Number(timestamp)) > MAX_AGE_MS) return false;
  const expected = Buffer.from(signatureV3(secret, input.method, input.uri, input.body, timestamp));
  const given = Buffer.from(signature);
  return expected.length === given.length && timingSafeEqual(expected, given);
}

function kindOf(event: WebhookEvent): "call" | "note" | undefined {
  if (event.objectTypeId && WATCHED_TYPES[event.objectTypeId]) return WATCHED_TYPES[event.objectTypeId];
  const prefix = String(event.subscriptionType ?? "").split(".")[0].toLowerCase();
  return LEGACY_TYPES[prefix];
}

/** Calls and notes only, one entry for each record, in arrival order. Events not in wakeOn are dropped. */
export function watchedChanges(events: unknown, portalId?: string, wakeOn: readonly string[] = DEFAULT_WAKE_ON): WatchedChange[] {
  if (!Array.isArray(events)) return [];
  const byId = new Map<string, WatchedChange>();
  for (const raw of events.slice(0, 100)) {
    if (!raw || typeof raw !== "object") continue;
    const event = raw as WebhookEvent;
    const kind = kindOf(event);
    const objectId = String(event.objectId ?? "");
    if (!kind || !/^\d+$/.test(objectId)) continue;
    const eventPortal = event.portalId === undefined ? undefined : String(event.portalId);
    if (portalId && eventPortal !== portalId) continue;
    if (!wakeOn.includes(wakeName(kind, event))) continue;
    const key = `${kind}:${objectId}`;
    const reason = [event.subscriptionType, event.propertyName].filter(Boolean).join(":") || "change";
    const entry = byId.get(key) ?? { kind, objectId, portalId: eventPortal, reasons: [] };
    if (!entry.reasons.includes(reason)) entry.reasons.push(reason);
    byId.set(key, entry);
  }
  return [...byId.values()];
}

/** The default call-to-tasks prompt. A guiding prompt to workshop, not business rules:
 *  the business's own workflows belong in Knowledge, and webhook.followUpPrompt replaces this text. */
export const DEFAULT_FOLLOW_UP_PROMPT = [
  "GOAL: Turn this call or note into the next steps a person must take, with the work already done where your tools allow it.",
  "READ: the transcript if HubSpot gives one, hs_call_summary (HubSpot's summary with follow-up actions), the recap, and hs_call_body (the rep's notes). Also the linked contact, company and open deals. Stop if all are empty: another event comes when one lands.",
  "KNOW: before you decide, recall what Knowledge holds about this customer and about how this business works. Follow it where it applies.",
  "DO BY YOURSELF: prepare the work. Pick a free time from the owner's HubSpot meetings, write the talking points, the email text or the booking message, and find the right open deal.",
  "DO NOT DO: send an email, an invite, a text or a quote; create or change a deal; change a contact. Draft these for the person instead.",
  "MAKE: one HubSpot task for each real next step, at most 5, linked to the contact, company and deal. Body lines: Heard (a short quote), Done for you (the draft), To accept (the one step for the person), From call <id>. Due: the date said, else the next business day. Owner: the call owner.",
  "NEW WORK WITH NO DEAL: a task with the draft deal fields (name, pipeline and stage from hs_pipelines, amount, close date).",
  "NO REPEATS: if a note \"Tasks made from call <id>\" exists, add only what is new. After you create, write that note on the contact and deal.",
  "REPORT: one line with the task subjects and anything you could not link.",
].join("\n");

export function followUpMessage(change: WatchedChange, prompt?: string): string {
  const tool = change.kind === "call" ? "hs_call_transcript" : "hs_notes (action get)";
  return [
    `A HubSpot ${change.kind} changed: id ${change.objectId} (${change.reasons.join(", ")}). Read it with ${tool}. Use the hubspot-inbound-triage skill for the tool steps.`,
    prompt?.trim() || DEFAULT_FOLLOW_UP_PROMPT,
  ].join("\n");
}

export type WebhookDeps = {
  secret: () => string | undefined;
  publicUrl: () => string | undefined;
  portalId: () => string | undefined;
  wakeOn?: () => readonly string[] | undefined;
  dispatch: (change: WatchedChange) => Promise<void>;
  log: { info: (msg: string) => void; warn: (msg: string) => void };
  now?: () => number;
};

const seen = new Map<string, number>();
function firstTime(key: string, now: number): boolean {
  for (const [k, at] of seen) if (now - at > 10 * 60 * 1000) seen.delete(k);
  if (seen.has(key)) return false;
  seen.set(key, now);
  return true;
}

async function readBody(req: IncomingMessage): Promise<string | undefined> {
  const chunks: Buffer[] = []; let size = 0;
  for await (const chunk of req) { size += (chunk as Buffer).length; if (size > MAX_BODY) return undefined; chunks.push(chunk as Buffer); }
  return Buffer.concat(chunks).toString("utf8");
}

function reply(res: ServerResponse, status: number, text: string) { res.statusCode = status; res.setHeader("content-type", "text/plain"); res.end(text); }

/** The route handler: check HubSpot's signature, answer at once, then start one follow-up for each new call or note. */
export function createWebhookHandler(deps: WebhookDeps) {
  return async (req: IncomingMessage, res: ServerResponse): Promise<boolean> => {
    if (req.method !== "POST") { reply(res, 405, "POST only"); return true; }
    const secret = deps.secret(); const base = deps.publicUrl();
    if (!secret || !base) { reply(res, 503, "webhook not configured"); return true; }
    const body = await readBody(req);
    if (body === undefined) { reply(res, 413, "too large"); return true; }
    const uri = new URL(req.url ?? WEBHOOK_PATH, base).toString();
    const ok = verifySignatureV3({ secret, method: "POST", uri, body, timestamp: header(req, "x-hubspot-request-timestamp"), signature: header(req, "x-hubspot-signature-v3"), now: deps.now?.() });
    if (!ok) { deps.log.warn("HubSpot webhook refused: bad or old signature."); reply(res, 401, "bad signature"); return true; }
    let events: unknown; try { events = JSON.parse(body); } catch { reply(res, 400, "bad json"); return true; }
    const now = deps.now?.() ?? Date.now();
    const changes = watchedChanges(events, deps.portalId(), deps.wakeOn?.() ?? DEFAULT_WAKE_ON).filter((c) => firstTime(`${c.kind}:${c.objectId}:${c.reasons.join(",")}`, now));
    reply(res, 200, "ok");
    for (const change of changes) {
      deps.dispatch(change).then(() => deps.log.info(`HubSpot ${change.kind} ${change.objectId}: follow-up started.`),
        (error: unknown) => deps.log.warn(`HubSpot ${change.kind} ${change.objectId}: follow-up not started (${error instanceof Error ? error.message : "error"}).`));
    }
    return true;
  };
}

function header(req: IncomingMessage, name: string): string | undefined { const v = req.headers[name]; return Array.isArray(v) ? v[0] : v; }
