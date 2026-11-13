import { Type } from "typebox";
import { defineFeatureContract } from "openclaw/plugin-sdk/feature-contract";

const Money = Type.Record(Type.String({ maxLength: 3 }), Type.Integer(), {
  description: "Amount in cents, per currency code.",
});

const Invoice = Type.Object({
  id: Type.String(),
  number: Type.String(),
  contact: Type.String(),
  status: Type.String(),
  total: Type.Number(),
  amountDue: Type.Number(),
  currency: Type.String(),
  date: Type.String(),
  dueDate: Type.Optional(Type.String()),
  updatedAt: Type.String(),
});

const View = Type.Union([
  Type.Literal("draft"),
  Type.Literal("awaiting"),
  Type.Literal("overdue"),
  Type.Literal("paid"),
  Type.Literal("void"),
]);

export const contract = defineFeatureContract({
  pluginId: "arcforgelabs-flow",
  operations: {
    summary: {
      kind: "query",
      description:
        "Read the accounts dashboard: invoice counts per view (draft, awaiting payment, overdue, paid, void), money owed and money overdue, and when the copy was last refreshed.",
      input: Type.Object({}, { additionalProperties: false }),
      output: Type.Object({
        connected: Type.Boolean(),
        lastSyncAt: Type.Optional(Type.String()),
        today: Type.String(),
        counts: Type.Object({
          draft: Type.Integer(),
          awaiting: Type.Integer(),
          overdue: Type.Integer(),
          paid: Type.Integer(),
          void: Type.Integer(),
        }),
        owed: Money,
        overdue: Money,
      }),
      tool: { name: "flow_summary", label: "Accounts summary" },
    },
    invoices: {
      kind: "query",
      description:
        "List sales invoices in one view: draft, awaiting (approved and not paid), overdue, paid or void. Overdue and awaiting list the oldest due date first.",
      input: Type.Object(
        {
          view: View,
          limit: Type.Optional(Type.Integer({ minimum: 1, maximum: 200 })),
        },
        { additionalProperties: false },
      ),
      output: Type.Object({ invoices: Type.Array(Invoice, { maxItems: 200 }) }),
      tool: { name: "flow_list_invoices", label: "List invoices" },
    },
  },
  events: {
    changed: Type.Object({ at: Type.String() }),
  },
});
