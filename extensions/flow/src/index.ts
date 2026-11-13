import { defineFeaturePlugin } from "openclaw/plugin-sdk/feature-plugin";
import { contract } from "./contract.js";
import { listView, summarise, todayIn } from "./ledger.js";
import { emptySource, type LedgerSource } from "./source.js";

/** Builds the operations over one source; exported for tests. */
export function handlers(source: LedgerSource, now: () => Date = () => new Date(), timeZone?: string) {
  return {
    summary: async () => {
      const today = todayIn(timeZone, now());
      const [status, invoices] = await Promise.all([source.status(), source.invoices()]);
      return { ...status, today, ...summarise(invoices, today) };
    },
    invoices: async ({ view, limit }: { view: "draft" | "awaiting" | "overdue" | "paid" | "void"; limit?: number }) => {
      const today = todayIn(timeZone, now());
      return { invoices: listView(await source.invoices(), view, today, limit ?? 50) };
    },
  };
}

export default defineFeaturePlugin({
  contract,
  name: "Flow by Arc Forge",
  description: "Accounts dashboard: invoices, money owed and overdue, managed by talking to your agent.",
  setup() {
    return handlers(emptySource);
  },
});
