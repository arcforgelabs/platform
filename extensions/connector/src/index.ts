import { Type } from "typebox";
import { defineToolPlugin } from "openclaw/plugin-sdk/tool-plugin";
import { createConsoleClient, runTicketAction, type TicketAccess, type TicketParams } from "./tickets.js";

const PLUGIN_ID = "arcforgelabs-connector";
const secretRef = Type.Object({ source: Type.Union([Type.Literal("env"), Type.Literal("file"), Type.Literal("exec"), Type.Literal("store")]), provider: Type.String(), id: Type.String() }, { additionalProperties: false });
const level = Type.Union([Type.Literal("none"), Type.Literal("read"), Type.Literal("write")]);

const configSchema = Type.Object(
  {
    consoleUrl: Type.Optional(Type.String({ pattern: "^https://", description: "The Arc Forge console. Default https://platform.arcforge.au." })),
    accessClientId: Type.Optional(Type.String({ minLength: 1, description: "This box's connector Access service token client ID." })),
    accessClientSecret: Type.Optional(Type.Union([Type.String({ minLength: 1 }), secretRef], { description: "This box's connector Access service token secret. Store it as a SecretRef." })),
    tickets: Type.Optional(
      Type.Object(
        {
          enabled: Type.Optional(Type.Boolean({ description: "Give the agent the support ticket tool. Default off." })),
          limit: Type.Optional(
            Type.Object(
              {
                own: Type.Optional(level),
                for: Type.Optional(level),
                boxes: Type.Optional(Type.Record(Type.String({ pattern: "^[bc][0-9a-hjkmnp-tv-z]{5}$" }), Type.Object({ opened: Type.Optional(level), for: Type.Optional(level) }, { additionalProperties: false }))),
                anyBox: Type.Optional(level),
                account: Type.Optional(level),
              },
              { additionalProperties: false, description: "Give the agent less ticket access than the console allows. The console's limit always applies." },
            ),
          ),
        },
        { additionalProperties: false },
      ),
    ),
  },
  { additionalProperties: false },
);

const params = Type.Object(
  {
    action: Type.Union(["list", "get", "open", "reply", "close", "reopen"].map((a) => Type.Literal(a))),
    id: Type.Optional(Type.String({ description: "The ticket id, for get, reply, close and reopen." })),
    title: Type.Optional(Type.String({ maxLength: 120, description: "A short title, for open." })),
    body: Type.Optional(Type.String({ maxLength: 4000, description: "The details for open, or the reply text. Never include passwords or keys." })),
    forBox: Type.Optional(Type.String({ description: "For open: the box ID the ticket is for. Leave out for this box; 'none' for the whole account." })),
  },
  { additionalProperties: false },
);

type Config = {
  consoleUrl?: string;
  accessClientId?: string;
  accessClientSecret?: unknown;
  tickets?: { enabled?: boolean; limit?: Partial<TicketAccess> };
};

/** The local limit with each level filled in; none where the user left a field out. */
function fullLimit(l: Partial<TicketAccess> | undefined): TicketAccess | undefined {
  if (!l) return undefined;
  const boxes: TicketAccess["boxes"] = {};
  for (const [id, b] of Object.entries(l.boxes ?? {})) boxes[id] = { opened: b?.opened ?? "none", for: b?.for ?? "none" };
  return { own: l.own ?? "none", for: l.for ?? "none", boxes, anyBox: l.anyBox ?? "none", account: l.account ?? "none" };
}

export async function supportTicket(cfg: Config, p: TicketParams, signal?: AbortSignal, fetchImpl?: typeof fetch): Promise<unknown> {
  if (!cfg.tickets?.enabled) throw new Error("Support tickets are off for this box. A box user can turn them on in the Arc Forge connector settings.");
  if (!cfg.accessClientId || typeof cfg.accessClientSecret !== "string") throw new Error("The connector has no console token yet. Ask Arc Forge support to connect this box.");
  const client = createConsoleClient({ baseUrl: cfg.consoleUrl ?? "https://platform.arcforge.au", clientId: cfg.accessClientId, clientSecret: cfg.accessClientSecret, signal, fetchImpl });
  return runTicketAction(client, p, fullLimit(cfg.tickets.limit));
}

const entry = defineToolPlugin({
  id: PLUGIN_ID,
  name: "Arc Forge connector",
  description: "The box's line to the Arc Forge console. Gives the agent a support ticket tool that files tickets with Arc Forge for this box or account.",
  configSchema,
  tools: (tool) => [
    tool({
      name: "arcforge_support_ticket",
      label: "Arc Forge support ticket",
      description:
        "Open, list, read, answer, close or reopen Arc Forge support tickets for this box or account. Use 'open' when the user asks for help from Arc Forge or something on the box is broken that the agent cannot fix. The Arc Forge console decides which tickets this agent may see and change.",
      parameters: params,
      async execute(p, c, context): Promise<unknown> {
        context.signal?.throwIfAborted();
        return { data: await supportTicket(liveConfig(context.api, c as Config), p as TicketParams, context.signal) };
      },
    }),
  ],
});

/** The live config, so a token added after start resolves without a restart. */
function liveConfig(api: unknown, captured: Config): Config {
  const a = api as { runtime?: { config?: { current?: () => unknown } }; config?: unknown; pluginConfig?: unknown } | undefined;
  if (!a) return captured;
  const current = (a.runtime?.config?.current?.() ?? a.config) as { plugins?: { entries?: Record<string, { config?: Config }> } } | undefined;
  const live = current?.plugins?.entries?.[PLUGIN_ID]?.config ?? (a.pluginConfig as Config | undefined);
  return live && Object.keys(live).length ? live : captured;
}

export default entry;
