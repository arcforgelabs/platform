import { defineFeaturePlugin } from "openclaw/plugin-sdk/feature-plugin";
import { contract } from "./contract.js";
import { listView, summarise, todayIn } from "./ledger.js";
import { emptySource, type LedgerSource } from "./source.js";
import { FlowStore } from "./storage/store.js";

type Ctx = { source: string };
const actorOf = (context?: Ctx) => (context?.source === "tool" ? "agent" : context?.source === "command" ? "command" : "operator");

/** Builds the operations over one ledger source and one store; exported for tests. */
export function handlers(source: LedgerSource, store: FlowStore, now: () => Date = () => new Date(), timeZone?: string) {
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
    organisations: async () => ({
      organisations: store.organisations().map(({ booksFile: _file, ...org }) => org),
    }),
    "organisation.add": async ({ label, xeroTenantId }: { label: string; xeroTenantId?: string }) => {
      const { booksFile: _file, ...org } = store.addOrganisation(label, xeroTenantId);
      return org;
    },
    "source.check": async ({ orgId, source: ref }: { orgId?: string; source: { provider: string; key: string; sha256: string } }) =>
      (await store.books(orgId)).sourceCheck(ref),
    "work.write": async (
      input: { orgId?: string; requestId: string; items: Parameters<Awaited<ReturnType<FlowStore["books"]>>["writeBatch"]>[0]["items"] },
      context?: Ctx,
    ) => (await store.books(input.orgId)).writeBatch({ requestId: input.requestId, actor: actorOf(context), items: input.items }),
    "work.get": async ({ orgId, id }: { orgId?: string; id: string }) => {
      const books = await store.books(orgId);
      const [item, history] = await Promise.all([books.getWorkItem(id), books.history(id)]);
      return { item, history: history.slice(-1000) };
    },
    rules: async ({ orgId }: { orgId?: string }) => ({ rules: await (await store.books(orgId)).rules() }),
    "rule.save": async (
      input: { orgId?: string; requestId: string; id?: string; revision?: number; rule: unknown },
      context?: Ctx,
    ) =>
      (await store.books(input.orgId)).saveRule({
        requestId: input.requestId,
        actor: actorOf(context),
        id: input.id,
        revision: input.revision,
        rule: input.rule,
      }),
    "rules.decide": async ({ orgId, id, trigger }: { orgId?: string; id: string; trigger?: "item_ready" | "source_changed" }) =>
      (await store.books(orgId)).decide({ id, trigger: trigger ?? "item_ready" }),
    inbox: async ({ orgId }: { orgId?: string }) => ({ open: (await (await store.books(orgId)).openInbox()).slice(0, 1000) }),
  };
}

export default defineFeaturePlugin({
  contract,
  name: "Flow by Arc Forge",
  description: "Accounts and work: Flow's own book of record, kept in sync with Xero, managed by talking to your agent.",
  setup(api) {
    const store = new FlowStore(() => api.runtime.state.resolveStateDir(process.env));
    api.registerService?.({ id: "flow-books", start() {}, stop: () => store.close() });
    return handlers(emptySource, store);
  },
});

