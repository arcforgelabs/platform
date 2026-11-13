import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, it } from "vitest";

// Runs the shipped script the way the automation runner does: an async body
// with tools as globals and the last run's state as trigger.state.
const file = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../automations/xero-sync.js");
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor;
const script = new AsyncFunction("trigger", "xero_changes", "flow_write_work_items", readFileSync(file, "utf8"));

type Page = { records: { id: string; sha256: string; updated_at: string; record: Record<string, unknown> }[]; next_page: number | null; newest_updated_at: string | null };
const hex = (n: number) => n.toString(16).padStart(64, "0");
const inv = (i: number, extra: Record<string, unknown> = {}) => ({
  id: `inv-${i}`, sha256: hex(i), updated_at: `2026-11-13T00:00:${String(i).padStart(2, "0")}.000Z`,
  record: { InvoiceNumber: `INV-${i}`, Status: "AUTHORISED", CurrencyCode: "AUD", Total: 110.1, ...extra },
});

function fakes(pages: Record<string, Page[]>) {
  const reads: unknown[] = [], writes: { requestId: string; items: unknown[] }[] = [];
  const xero = async (input: { kind: string; page: number }) => {
    reads.push(input);
    const page = pages[input.kind]?.[input.page - 1] ?? { records: [], next_page: null, newest_updated_at: null };
    return { ok: true, payload: page };
  };
  const flow = async (input: { requestId: string; items: unknown[] }) => {
    writes.push(input);
    return { outcomes: input.items.map(() => ({ outcome: "created", id: "x" })) };
  };
  return { reads, writes, xero, flow };
}

it("maps Xero invoices to Flow work items in whole cents, with the Xero ID and hash as the source", async () => {
  const f = fakes({ invoices: [{ records: [inv(1)], next_page: null, newest_updated_at: "2026-11-13T00:00:01.000Z" }] });
  const result = await script(undefined, f.xero, f.flow);
  expect(f.writes[0]!.items).toEqual([
    { kind: "invoice", state: "authorised", displayRef: "INV-1", currency: "AUD", amountCents: 11010, source: { provider: "xero", key: "inv-1", sha256: hex(1) } },
  ]);
  expect(result.state.cursors).toEqual({ invoices: "2026-11-13T00:00:01.000Z" });
  expect(result.notify).toMatch(/1 new/);
});

it("follows pages, then reads only changes since the saved cursor on the next run", async () => {
  const f = fakes({
    bills: [
      { records: [inv(1)], next_page: 2, newest_updated_at: "2026-11-13T00:00:01.000Z" },
      { records: [inv(2)], next_page: null, newest_updated_at: "2026-11-13T00:00:02.000Z" },
    ],
  });
  const first = await script(undefined, f.xero, f.flow);
  expect(f.writes.map((w) => (w.items[0] as { kind: string }).kind)).toEqual(["bill", "bill"]);
  const g = fakes({});
  const second = await script({ state: first.state }, g.xero, g.flow);
  expect(g.reads).toContainEqual({ kind: "bills", since: "2026-11-13T00:00:02.000Z", page: 1 });
  expect(g.writes).toEqual([]);
  expect(second.notify).toBeUndefined();
});

it("a failed Xero read throws, so the run fails and no cursor moves", async () => {
  const failing = async () => ({ ok: false, error: "not signed in" });
  await expect(script({ state: { cursors: { invoices: "2026-11-01T00:00:00.000Z" } } }, failing, async () => ({}))).rejects.toThrow("not signed in");
});

it("stops inside the call budget and continues from the saved page next run", async () => {
  const many = Array.from({ length: 200 }, (_, i) => ({ records: [inv(i % 50)], next_page: i + 2, newest_updated_at: "2026-11-13T00:00:00.000Z" }));
  const f = fakes({ invoices: many });
  const first = await script(undefined, f.xero, f.flow);
  expect(f.reads.length + f.writes.length).toBeLessThanOrEqual(180);
  expect(first.state.pending.invoices.page).toBe(91);
  expect(first.state.cursors.invoices).toBeUndefined();
  expect(first.notify).toMatch(/more next run/);
  const g = fakes({ invoices: many });
  await script({ state: first.state }, g.xero, g.flow);
  expect(g.reads[0]).toEqual({ kind: "invoices", page: 91 });
});

it("request IDs are fixed per page, so a repeated run replays instead of writing twice", async () => {
  const pages = { invoices: [{ records: [inv(1)], next_page: null, newest_updated_at: "2026-11-13T00:00:01.000Z" }] };
  const a = fakes(pages), b = fakes(pages);
  await script(undefined, a.xero, a.flow);
  await script(undefined, b.xero, b.flow);
  expect(a.writes[0]!.requestId).toBe(b.writes[0]!.requestId);
  expect(a.writes[0]!.requestId).toMatch(/^[A-Za-z0-9_-]{8,96}$/);
});
