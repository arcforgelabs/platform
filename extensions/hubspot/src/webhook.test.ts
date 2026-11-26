import { PassThrough } from "node:stream";
import { describe, expect, it } from "vitest";
import { createWebhookHandler, signatureV3, verifySignatureV3, WAKE_EVENTS, watchedChanges, type WatchedChange } from "./webhook.js";

const SECRET = "fixture-secret"; const BASE = "https://c0test-hooks.example.com"; const NOW = 1_800_000_000_000;

function request(body: string, headers: Record<string, string>, method = "POST") {
  const req = new PassThrough() as any; req.method = method; req.url = "/hubspot/webhook"; req.headers = headers; req.end(body); return req;
}
function response() { const res: any = { statusCode: 0, headers: {}, body: "", setHeader(k: string, v: string) { this.headers[k] = v; }, end(b: string) { this.body = b; } }; return res; }
function signed(body: string, at = NOW) { return { "x-hubspot-request-timestamp": String(at), "x-hubspot-signature-v3": signatureV3(SECRET, "POST", `${BASE}/hubspot/webhook`, body, String(at)) }; }
function handler(dispatched: WatchedChange[], portal?: string, wakeOn?: readonly string[]) {
  return createWebhookHandler({ secret: () => SECRET, publicUrl: () => BASE, portalId: () => portal, wakeOn: () => wakeOn, now: () => NOW, log: { info() {}, warn() {} }, dispatch: async (c) => { dispatched.push(c); } });
}

describe("HubSpot webhook", () => {
  it("checks the v3 signature and its age", () => {
    const body = "[]"; const h = signed(body);
    expect(verifySignatureV3({ secret: SECRET, method: "POST", uri: `${BASE}/hubspot/webhook`, body, timestamp: h["x-hubspot-request-timestamp"], signature: h["x-hubspot-signature-v3"], now: NOW })).toBe(true);
    expect(verifySignatureV3({ secret: SECRET, method: "POST", uri: `${BASE}/hubspot/webhook`, body: "[1]", timestamp: h["x-hubspot-request-timestamp"], signature: h["x-hubspot-signature-v3"], now: NOW })).toBe(false);
    expect(verifySignatureV3({ secret: SECRET, method: "POST", uri: `${BASE}/hubspot/webhook`, body, timestamp: h["x-hubspot-request-timestamp"], signature: h["x-hubspot-signature-v3"], now: NOW + 6 * 60_000 })).toBe(false);
  });

  it("keeps calls and notes, one per record, for the right portal only", () => {
    const events = [
      { objectTypeId: "0-48", objectId: 11, portalId: 7, subscriptionType: "object.creation" },
      { objectTypeId: "0-48", objectId: 11, portalId: 7, subscriptionType: "object.propertyChange", propertyName: "hs_call_has_transcript" },
      { objectTypeId: "0-46", objectId: 12, portalId: 7, subscriptionType: "object.creation" },
      { objectTypeId: "0-1", objectId: 13, portalId: 7, subscriptionType: "object.creation" },
      { objectTypeId: "0-48", objectId: 14, portalId: 8, subscriptionType: "object.creation" },
      { objectTypeId: "0-48", objectId: "x", portalId: 7 },
    ];
    expect(watchedChanges(events, "7", WAKE_EVENTS)).toEqual([
      { kind: "call", objectId: "11", portalId: "7", reasons: ["object.creation", "object.propertyChange:hs_call_has_transcript"] },
      { kind: "note", objectId: "12", portalId: "7", reasons: ["object.creation"] },
    ]);
  });

  it("refuses an unsigned request and starts nothing", async () => {
    const dispatched: WatchedChange[] = []; const res = response();
    await handler(dispatched)(request('[{"objectTypeId":"0-48","objectId":1}]', { "x-hubspot-request-timestamp": String(NOW), "x-hubspot-signature-v3": "bad" }), res);
    expect(res.statusCode).toBe(401); expect(dispatched).toEqual([]);
  });

  it("answers 200 and starts one follow-up for a signed call event, once", async () => {
    const dispatched: WatchedChange[] = []; const h = handler(dispatched, "7");
    const body = JSON.stringify([{ eventId: 1, objectTypeId: "0-48", objectId: 21, portalId: 7, subscriptionType: "object.propertyChange", propertyName: "hs_call_summary" }]);
    const res = response(); await h(request(body, signed(body)), res);
    const again = response(); await h(request(body, signed(body)), again);
    await new Promise((r) => setTimeout(r, 0));
    expect([res.statusCode, again.statusCode]).toEqual([200, 200]);
    expect(dispatched.map((c) => c.objectId)).toEqual(["21"]);
  });

  it("wakes only on the summary and new notes by default, and on what webhook.wakeOn lists", async () => {
    const events = [
      { objectTypeId: "0-48", objectId: 31, portalId: 7, subscriptionType: "object.creation" },
      { objectTypeId: "0-48", objectId: 31, portalId: 7, subscriptionType: "object.propertyChange", propertyName: "hs_call_body" },
      { objectTypeId: "0-48", objectId: 32, portalId: 7, subscriptionType: "object.propertyChange", propertyName: "hs_call_summary" },
      { objectTypeId: "0-46", objectId: 33, portalId: 7, subscriptionType: "object.creation" },
    ];
    expect(watchedChanges(events, "7").map((c) => c.objectId)).toEqual(["32", "33"]);
    expect(watchedChanges(events, "7", ["call.creation"]).map((c) => c.objectId)).toEqual(["31"]);
    expect(watchedChanges(events, "7", [])).toEqual([]);
    const dispatched: WatchedChange[] = []; const body = JSON.stringify(events.slice(0, 1));
    const res = response(); await handler(dispatched, "7")(request(body, signed(body)), res);
    await new Promise((r) => setTimeout(r, 0));
    expect(res.statusCode).toBe(200); expect(dispatched).toEqual([]);
    await handler(dispatched, "7", ["call.creation"])(request(body, signed(body)), response());
    await new Promise((r) => setTimeout(r, 0));
    expect(dispatched.map((c) => c.objectId)).toEqual(["31"]);
  });

  it("refuses GET and a missing setup", async () => {
    const res = response(); await handler([])(request("", {}, "GET"), res); expect(res.statusCode).toBe(405);
    const off = createWebhookHandler({ secret: () => undefined, publicUrl: () => BASE, portalId: () => undefined, log: { info() {}, warn() {} }, dispatch: async () => {} });
    const res2 = response(); await off(request("[]", {}), res2); expect(res2.statusCode).toBe(503);
  });
});
describe("follow-up without a transcript", () => {
  it("tells the agent to use the call notes and summary, and to check the source note before it creates", async () => {
    const { followUpMessage } = await import("./webhook.js");
    const text = followUpMessage({ kind: "call", objectId: "11", reasons: ["object.creation"] });
    expect(text).toContain("hs_call_summary");
    expect(text).toContain("Tasks made from call");
    expect(text).not.toContain("If it has no transcript yet, stop");
  });
});
describe("follow-up prompt", () => {
  it("uses the configured prompt in place of the built-in one, and keeps the record line", async () => {
    const { followUpMessage, DEFAULT_FOLLOW_UP_PROMPT } = await import("./webhook.js");
    const text = followUpMessage({ kind: "call", objectId: "12", reasons: ["object.creation"] }, "Make one task only.");
    expect(text).toContain("id 12");
    expect(text).toContain("Make one task only.");
    expect(text).not.toContain(DEFAULT_FOLLOW_UP_PROMPT);
    expect(followUpMessage({ kind: "call", objectId: "12", reasons: [] }, "  ")).toContain(DEFAULT_FOLLOW_UP_PROMPT);
  });
});
