import { defineControlUiPlugin, type ControlUiViewContext } from "openclaw/plugin-sdk/control-ui";
import { createFeatureClient } from "openclaw/plugin-sdk/feature-contract";
import { contract } from "./contract.js";
import "./control-ui.css";

/**
 * Flow's native screens: one page (and a side panel for phones) with four
 * tabs over the book of record. Overview counts, Work lists items, Changes
 * lets a person apply or keep each change from Xero, Rules turns rules on
 * and off. A person's tap here is the approval: the gate only asks agents
 * and scripts (src/rules/gate.ts).
 */

type Item = { id: string; kind: string; displayRef: string | null; state: string; currency: string | null; amountCents: number | null; updatedAt: string };
type Hit = { ruleId: string; name: string; action: string; note: string | null };
type Change = {
  verdict: "proceed" | "hold" | "skip" | "no_charge";
  hits: Hit[];
  flags: Hit[];
  change: { sequence: number; provider: string; item: Item; proposed: { state: string; amountCents?: number; currency?: string; displayRef?: string } };
};
type Rule = {
  id: string; revision: number; name: string; enabled: boolean; trigger: string; kinds?: string[];
  conditions: { field: string; test: string; value?: unknown }[]; action: { kind: string; note?: string };
};
type Counts = { byKind: { kind: string; state: string; count: number }[]; openChanges: number };

const TABS = [
  ["overview", "Overview"],
  ["work", "Work"],
  ["changes", "Changes"],
  ["rules", "Rules"],
] as const;
type Tab = (typeof TABS)[number][0];

const KINDS: Array<[string, string]> = [
  ["invoice", "Invoices"],
  ["bill", "Bills"],
  ["payment", "Payments"],
  ["credit_note", "Credits"],
  ["job", "Jobs"],
];
const KIND_LABEL: Record<string, string> = { invoice: "Invoice", bill: "Bill", payment: "Payment", credit_note: "Credit", job: "Job", status_update: "Update" };
const VERDICT: Record<Change["verdict"], string> = { proceed: "Ready", hold: "Needs a person", skip: "Person only", no_charge: "No charge" };
const THEN: Record<string, string> = { hold: "a person decides", skip: "only a person acts", flag: "add a note", no_charge: "keep, never bill" };
const WHEN: Record<string, string> = { item_ready: "an item is ready", source_changed: "Xero changes a record" };

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function money(cents: number | null | undefined, currency: string | null | undefined): string {
  if (cents === null || cents === undefined) return "—";
  if (!currency) return (cents / 100).toFixed(2);
  return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(cents / 100);
}

const ref = (item: Item) => item.displayRef ?? KIND_LABEL[item.kind] ?? item.kind;
const sentence = (r: Rule) => {
  const shown = (v: unknown): string => (Array.isArray(v) ? v.map(shown).join(", ") : VALUE[String(v)] ?? String(v));
  const ifs = r.conditions.map((c) => `${FIELD[c.field] ?? c.field} ${c.test.replace(/_/g, " ")}${c.value === undefined ? "" : ` ${shown(c.value)}`}`);
  return `When ${WHEN[r.trigger] ?? r.trigger}, if ${ifs.join(" and ")}, then ${THEN[r.action.kind] ?? r.action.kind}.`;
};
const FIELD: Record<string, string> = { kind: "kind", state: "state", amount: "amount", currency: "currency", age_days: "age (days)", display_ref: "number", source: "source" };
const VALUE: Record<string, string> = { xero: "Xero" };
const requestId = () => `ui-${crypto.randomUUID()}`;

function mountAccounts(container: HTMLElement, context: ControlUiViewContext<unknown>, compact: boolean) {
  const feature = createFeatureClient(contract, context.host);
  const root = el("section", compact ? "flow-dash flow-dash--compact" : "flow-dash");
  const title = el("h1", "flow-title", "Accounts");
  const tabs = el("div", "flow-tabs");
  tabs.setAttribute("role", "tablist");
  const body = el("div", "flow-body");
  body.setAttribute("aria-live", "polite");
  root.append(title, tabs, body);
  container.append(root);

  let stop: (() => void) | undefined;
  let kindFilter: string | undefined;
  const fail = (error: Error) => {
    if (context.signal.aborted) return;
    body.replaceChildren(
      el("p", "flow-empty", /No organisation/.test(error.message) ? "No books yet. Ask your agent to set up Flow." : `Flow could not load: ${error.message}`),
    );
  };
  const act = async (button: HTMLButtonElement, run: () => Promise<unknown>) => {
    button.disabled = true;
    try {
      await run();
    } catch (error) {
      button.disabled = false;
      button.title = (error as Error).message;
      button.classList.add("flow-btn--error");
    }
  };

  const views: Record<Tab, () => () => void> = {
    overview: () =>
      feature.watch("work.counts", {}, {
        events: ["changed"],
        onError: fail,
        onChange: (value) => {
          const c = value as Counts;
          const cards = el("div", "flow-cards");
          const card = (label: string, text: string, tone?: string, go?: Tab) => {
            const node = el(go ? "button" : "div", tone ? `flow-card flow-card--${tone}` : "flow-card");
            node.append(el("span", "flow-card-label", label), el("strong", "flow-card-value", text));
            if (go) node.addEventListener("click", () => show(go));
            return node;
          };
          cards.append(card("Needs a person", String(c.openChanges), c.openChanges ? "alert" : undefined, "changes"));
          for (const [kind, label] of KINDS) {
            const rows = c.byKind.filter((r) => r.kind === kind);
            if (rows.length) cards.append(card(label, String(rows.reduce((n, r) => n + r.count, 0))));
          }
          body.replaceChildren(cards);
          if (!c.byKind.length) body.append(el("p", "flow-empty", "No work yet. The Xero sync fills this in."));
        },
      }),
    work: () =>
      feature.watch("work.list", { ...(kindFilter ? { kind: kindFilter as never } : {}), limit: 100 }, {
        events: ["changed"],
        onError: fail,
        onChange: (value) => {
          const items = (value as { items: Item[] }).items;
          const chips = el("div", "flow-chips");
          for (const [kind, label] of [["", "All"], ...KINDS]) {
            const chip = el("button", kind === (kindFilter ?? "") ? "flow-chip flow-chip--on" : "flow-chip", label);
            chip.setAttribute("aria-pressed", String(kind === (kindFilter ?? "")));
            chip.addEventListener("click", () => {
              kindFilter = kind || undefined;
              show("work");
            });
            chips.append(chip);
          }
          const list = el("ul", "flow-list");
          for (const item of items) {
            const row = el("li", "flow-row");
            const main = el("div", "flow-row-main");
            main.append(el("strong", "", ref(item)), el("span", "flow-muted", `${KIND_LABEL[item.kind] ?? item.kind} · ${item.state.toLowerCase()}`));
            row.append(main, el("span", "flow-amount", money(item.amountCents, item.currency)));
            list.append(row);
          }
          body.replaceChildren(chips, items.length ? list : el("p", "flow-empty", "Nothing here."));
        },
      }),
    changes: () =>
      feature.watch("changes", { limit: 100 }, {
        events: ["changed"],
        onError: fail,
        onChange: (value) => {
          const changes = (value as { changes: Change[] }).changes;
          if (!changes.length) {
            body.replaceChildren(el("p", "flow-empty", "No changes wait for you."));
            return;
          }
          const list = el("ul", "flow-list");
          for (const c of changes) {
            const { item, proposed, sequence } = c.change;
            const row = el("li", "flow-change");
            const head = el("div", "flow-row-main");
            head.append(el("strong", "", ref(item)), el("span", `flow-pill flow-pill--${c.verdict}`, VERDICT[c.verdict]));
            const diff = el("p", "flow-diff");
            diff.textContent = `${item.state.toLowerCase()} → ${proposed.state.toLowerCase()} · ${money(item.amountCents, item.currency)} → ${money(proposed.amountCents ?? null, proposed.currency ?? item.currency)}`;
            row.append(head, diff);
            for (const hit of [...c.hits, ...c.flags]) row.append(el("p", "flow-muted", `${hit.name}${hit.note ? `: ${hit.note}` : ""}`));
            const buttons = el("div", "flow-actions");
            const apply = el("button", "flow-btn flow-btn--primary", "Apply");
            apply.setAttribute("aria-label", `Apply the Xero change to ${ref(item)}`);
            apply.addEventListener("click", () => act(apply, () => feature.invoke("change.apply", { requestId: requestId(), sequence })));
            const keep = el("button", "flow-btn", "Keep");
            keep.setAttribute("aria-label", `Keep Flow's record for ${ref(item)}`);
            keep.addEventListener("click", () => act(keep, () => feature.invoke("change.dismiss", { requestId: requestId(), sequence })));
            buttons.append(apply, keep);
            row.append(buttons);
            list.append(row);
          }
          body.replaceChildren(list);
        },
      }),
    rules: () =>
      feature.watch("rules", {}, {
        events: ["changed"],
        onError: fail,
        onChange: (value) => {
          const rules = (value as { rules: Rule[] }).rules;
          const list = el("ul", "flow-list");
          for (const r of rules) {
            const row = el("li", "flow-row");
            const main = el("div", "flow-row-main flow-row-main--stack");
            main.append(el("strong", "", r.name), el("span", "flow-muted", sentence(r)));
            const toggle = el("button", r.enabled ? "flow-switch flow-switch--on" : "flow-switch");
            toggle.setAttribute("role", "switch");
            toggle.setAttribute("aria-checked", String(r.enabled));
            toggle.setAttribute("aria-label", `${r.name}: ${r.enabled ? "on" : "off"}`);
            toggle.title = r.enabled ? "On" : "Off";
            toggle.addEventListener("click", () => {
              const { id, revision, name, trigger, kinds, conditions, action } = r;
              const rule = { name, enabled: !r.enabled, trigger, ...(kinds ? { kinds } : {}), conditions, action };
              void act(toggle, () => feature.invoke("rule.save", { requestId: requestId(), id, revision, rule: rule as never }));
            });
            row.append(main, toggle);
            list.append(row);
          }
          body.replaceChildren(list);
        },
      }),
  };

  const buttons = new Map<Tab, HTMLButtonElement>();
  for (const [id, label] of TABS) {
    const tab = el("button", "flow-tab", label);
    tab.setAttribute("role", "tab");
    tab.addEventListener("click", () => show(id));
    buttons.set(id, tab);
    tabs.append(tab);
  }
  function show(tab: Tab) {
    stop?.();
    for (const [id, button] of buttons) {
      button.setAttribute("aria-selected", String(id === tab));
      button.classList.toggle("flow-tab--on", id === tab);
    }
    body.replaceChildren(el("p", "flow-empty", "Loading…"));
    stop = views[tab]();
  }
  show("overview");
  return { dispose: () => { stop?.(); root.remove(); } };
}

export default defineControlUiPlugin({
  id: contract.pluginId,
  activate(host) {
    host.ui.registerPage({ id: "accounts", label: "Accounts", mount: (c, ctx) => mountAccounts(c, ctx, false) });
    host.ui.registerNavigation({ id: "accounts", label: "Accounts", page: { id: "accounts" }, icon: "barChart" });
    host.ui.registerPanel({ id: "accounts", label: "Accounts", mount: (c, ctx) => mountAccounts(c, ctx, true) });
  },
});
