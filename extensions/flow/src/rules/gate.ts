/**
 * Gates for Flow's money changes. The rules decide (engine.ts); OpenClaw's
 * plugin approval asks the person (before_tool_call → requireApproval), bound
 * to the signed-in operator and checked by the Gateway.
 *
 * The operation checks again on its own: an agent or a script may settle a
 * held change only with a one-time grant that a person's approval created in
 * this process. A path that skips the hook (or a forged parameter) finds no
 * grant and is refused. A person in Flow's own screens (operator) is the
 * approval.
 *
 * Lobster's SDK resume token is plain base64 JSON with the items inside and
 * no signature, so Flow never trusts items carried in a token: it re-reads
 * the book and binds each grant to the exact inbox entry and its hash.
 */
import type { InboxEntry } from "../storage/books.js";
import type { Decision } from "./engine.js";

const GRANT_MS = 15 * 60_000;

/** One-time approvals, in memory only, so nothing outside this process can make one. */
export class Grants {
  private readonly grants = new Map<string, number>();
  constructor(private readonly now: () => number = Date.now) {}

  static key(orgId: string, change: Pick<InboxEntry, "sequence" | "sha256">): string {
    return `${orgId}:${change.sequence}:${change.sha256}`;
  }

  add(key: string): void {
    this.grants.set(key, this.now() + GRANT_MS);
  }

  /** Use a grant once. False when there is none or it expired. */
  take(key: string): boolean {
    const until = this.grants.get(key);
    this.grants.delete(key);
    return until !== undefined && until > this.now();
  }
}

/** The change needs a person, and no approval was given. */
export class NeedsPerson extends Error {
  override name = "NeedsPerson";
}

const money = (cents: number | null | undefined, currency: string | null | undefined) =>
  cents === null || cents === undefined ? "no amount" : `${(cents / 100).toFixed(2)}${currency ? ` ${currency}` : ""}`;

/** Plain words for the approval prompt: what changes and which rules ask. No secrets or customer details beyond the record number. */
export function describeChange(decision: Decision & { change: InboxEntry }): { title: string; description: string } {
  const { item, proposed, provider } = decision.change;
  const ref = item.displayRef ?? item.kind;
  const parts = [
    `${ref}: ${item.state} → ${proposed.state}`,
    `${money(item.amountCents, item.currency)} → ${money(proposed.amountCents, proposed.currency ?? item.currency)}`,
    ...decision.hits.map((h) => `Rule "${h.name}"${h.note ? `: ${h.note}` : ""}`),
  ];
  return { title: `Apply a ${provider} change to ${ref}`.slice(0, 80), description: parts.join(". ").slice(0, 512) };
}

/** Whether the rules let this actor settle the change now. Throws NeedsPerson when not. */
export function checkApply(
  decision: Decision & { change: InboxEntry },
  actor: string,
  takeGrant: () => boolean,
): void {
  const why = decision.hits.map((h) => `rule "${h.name}"`).join(", ");
  if (decision.verdict === "skip") {
    if (actor !== "operator") throw new NeedsPerson(`${why}: automations never act on this change. A person settles it in Flow.`);
    return;
  }
  if (decision.verdict === "proceed" || actor === "operator") return;
  if (!takeGrant()) throw new NeedsPerson(`${why}: this change needs a person's approval.`);
}
