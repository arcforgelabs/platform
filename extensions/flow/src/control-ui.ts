import { defineControlUiPlugin, type ControlUiViewContext } from "openclaw/plugin-sdk/control-ui";
import { createFeatureClient } from "openclaw/plugin-sdk/feature-contract";
import { contract } from "./contract.js";
import "./control-ui.css";

type Summary = {
  connected: boolean;
  lastSyncAt?: string;
  counts: Record<string, number>;
  owed: Record<string, number>;
  overdue: Record<string, number>;
};

const VIEWS: Array<[string, string]> = [
  ["draft", "Draft"],
  ["awaiting", "Awaiting payment"],
  ["overdue", "Overdue"],
  ["paid", "Paid"],
  ["void", "Void"],
];

function money(byCurrency: Record<string, number>): string {
  const parts = Object.entries(byCurrency).map(([currency, cents]) =>
    new Intl.NumberFormat(undefined, { style: "currency", currency }).format(cents / 100),
  );
  return parts.length ? parts.join(" · ") : "0";
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, className?: string, text?: string) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** One dashboard view, used by the page and by the side panel. */
function mountDashboard(container: HTMLElement, context: ControlUiViewContext<unknown>, compact: boolean) {
  const feature = createFeatureClient(contract, context.host);
  const root = el("section", compact ? "flow-dash flow-dash--compact" : "flow-dash");
  root.setAttribute("aria-live", "polite");
  const title = el("h1", "flow-title", "Accounts");
  const body = el("div", "flow-body", "Loading…");
  root.append(title, body);
  container.append(root);

  const render = (s: Summary) => {
    body.replaceChildren();
    if (!s.connected) {
      body.append(el("p", "flow-empty", "No accounts are set up yet. Ask your agent to set up Flow."));
    }
    const cards = el("div", "flow-cards");
    const card = (label: string, value: string, tone?: string) => {
      const c = el("div", tone ? `flow-card flow-card--${tone}` : "flow-card");
      c.append(el("span", "flow-card-label", label), el("strong", "flow-card-value", value));
      return c;
    };
    cards.append(card("Owed", money(s.owed)), card("Overdue", money(s.overdue), "alert"));
    const tabs = el("ul", "flow-views");
    for (const [id, label] of VIEWS) {
      const item = el("li", "flow-view");
      item.append(el("span", "", label), el("strong", "", String(s.counts[id] ?? 0)));
      tabs.append(item);
    }
    body.append(cards, tabs);
    if (s.lastSyncAt) body.append(el("p", "flow-meta", `Updated ${new Date(s.lastSyncAt).toLocaleString()}`));
  };

  const stop = feature.watch("summary", {}, {
    events: ["changed"],
    onChange: (s) => { if (!context.signal.aborted) render(s as Summary); },
    onError: (error) => { if (!context.signal.aborted) body.textContent = `Flow could not load: ${error.message}`; },
  });
  return { dispose: () => { stop(); root.remove(); } };
}

export default defineControlUiPlugin({
  id: contract.pluginId,
  activate(host) {
    host.ui.registerPage({ id: "accounts", label: "Accounts", mount: (c, ctx) => mountDashboard(c, ctx, false) });
    host.ui.registerNavigation({ id: "accounts", label: "Accounts", page: { id: "accounts" }, icon: "barChart" });
    host.ui.registerPanel({ id: "accounts", label: "Accounts", mount: (c, ctx) => mountDashboard(c, ctx, true) });
  },
});
