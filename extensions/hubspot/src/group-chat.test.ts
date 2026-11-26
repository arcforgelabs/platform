import { describe, expect, it } from "vitest";
import { DEFAULT_CATEGORY, groupChat } from "./index.js";

/** A session store with one entry, behind the runtime patch call the plugin uses. */
function fakeApi(entry: Record<string, unknown>, fail = false) {
  const calls: any[] = []; const warnings: string[] = [];
  const api: any = {
    logger: { info() {}, warn: (m: string) => warnings.push(m) },
    runtime: { agent: { session: { prepareSessionEntryPatch: async (p: any) => {
      calls.push(p); if (fail) throw new Error("store busy");
      const patch = await p.prepare(entry); if (patch) Object.assign(entry, patch); return entry;
    } } } },
  };
  return { api, calls, warnings };
}
const KEY = "agent:reef:hubspot:call:11";

describe("HubSpot chat group", () => {
  it("puts a new HubSpot chat in HubSpot Automations, without touching its activity time", async () => {
    const entry: Record<string, unknown> = {}; const { api, calls } = fakeApi(entry);
    await groupChat(api, "reef", KEY, undefined);
    expect(entry.category).toBe(DEFAULT_CATEGORY);
    expect(calls[0]).toMatchObject({ agentId: "reef", sessionKey: KEY, preserveActivity: true });
  });
  it("uses the configured group, and an empty value turns grouping off", async () => {
    const named: Record<string, unknown> = {}; await groupChat(fakeApi(named).api, "reef", KEY, " HubSpot ");
    expect(named.category).toBe("HubSpot");
    const off = fakeApi({}); await groupChat(off.api, "reef", KEY, "");
    expect(off.calls).toEqual([]);
  });
  it("keeps a group that the user chose", async () => {
    const entry: Record<string, unknown> = { category: "Eli's calls" };
    await groupChat(fakeApi(entry).api, "reef", KEY, undefined);
    expect(entry.category).toBe("Eli's calls");
  });
  it("never stops the follow-up when grouping fails or the Gateway is older", async () => {
    const failing = fakeApi({}, true);
    await expect(groupChat(failing.api, "reef", KEY, undefined)).resolves.toBeUndefined();
    expect(failing.warnings[0]).toContain("was not grouped: store busy");
    await expect(groupChat({ logger: { warn() {} }, runtime: {} } as any, "reef", KEY, undefined)).resolves.toBeUndefined();
  });
});
