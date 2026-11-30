import {describe, expect, it, vi} from "vitest";
import {readFileSync} from "node:fs";
import {resolve} from "node:path";
import entry from "./index.js";
import {getToolPluginMetadata} from "openclaw/plugin-sdk/tool-plugin";

const expectedTools = [
  "fergus_status",
  "fergus_jobs",
  "fergus_quotes",
  "fergus_calendar",
  "fergus_customers",
  "fergus_sites",
  "fergus_contacts",
  "fergus_users",
  "fergus_notes",
  "fergus_tasks",
  "fergus_files",
  "fergus_enquiries",
  "fergus_invoices",
  "fergus_time",
  "fergus_stock",
  "fergus_pricebooks",
  "fergus_favourites",
];

describe("fergus plugin", () => {
  it("declares the full official-API tool surface", () => {
    expect(getToolPluginMetadata(entry)?.id).toBe("arcforgelabs-fergus");
    expect(getToolPluginMetadata(entry)?.tools.map((tool) => tool.name)).toEqual(expectedTools);
  });

  it("allows installation before authentication and separates the optional settings", () => {
    const manifest = JSON.parse(
      readFileSync(resolve(import.meta.dirname, "../openclaw.plugin.json"), "utf8"),
    );
    expect(manifest.configSchema).not.toHaveProperty("required");
    expect(getToolPluginMetadata(entry)?.configSchema).toEqual(manifest.configSchema);
    expect(manifest.configGroups.map(({properties}: {properties: string[]}) => properties)).toEqual([
      ["apiToken"],
      ["companyId", "maxRequestsPerMinute", "timezone"],
    ]);
    expect(manifest.uiHints.apiToken.sensitive).toBe(true);
    for (const field of ["companyId", "maxRequestsPerMinute", "timezone"]) {
      expect(manifest.uiHints[field].advanced).toBe(true);
    }
  });

  it.each([
    [{}, "Fergus is not connected"],
    [{apiToken: {source: "store", provider: "default", id: "SYNTHETIC"}}, "did not resolve"],
  ])("does not make a request without a resolved PAT", async (pluginConfig, expected) => {
    const tools = new Map<string, {name: string; execute: (id: string, params: object) => Promise<unknown>}>();
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    try {
      entry.register({
        pluginConfig,
        registerTool: (tool: {name: string; execute: (id: string, params: object) => Promise<unknown>}) =>
          tools.set(tool.name, tool),
      } as unknown as Parameters<typeof entry.register>[0]);
      await expect(tools.get("fergus_status")!.execute("test", {})).rejects.toThrow(expected);
      expect(fetch).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("accepts protected store SecretRefs", () => {
    const manifest = readFileSync(resolve(import.meta.dirname, "../openclaw.plugin.json"), "utf8");
    expect(manifest).toContain('"const": "store"');
    expect(manifest).toContain('"path": "apiToken"');
    expect(manifest).not.toContain('"filePath"');
    expect(manifest).not.toContain("privateIntegrationToken");
    expect(manifest).not.toContain("locationId");
  });

  it("exposes every tool through intended profiles with explicit safety metadata", () => {
    const manifest = JSON.parse(
      readFileSync(resolve(import.meta.dirname, "../openclaw.plugin.json"), "utf8"),
    );
    expect(Object.keys(manifest.toolMetadata)).toEqual(expectedTools);
    for (const name of expectedTools) {
      expect(manifest.toolMetadata[name].profiles).toEqual(["coding", "full"]);
      expect(manifest.toolMetadata[name].replaySafe).toBe(name === "fergus_status");
      expect(manifest.toolMetadata[name].sideEffecting).toBe(name !== "fergus_status");
    }
  });

  it("declares an OpenClaw floor without an upper bound", () => {
    const pkg = JSON.parse(readFileSync(resolve(import.meta.dirname, "../package.json"), "utf8"));
    expect(pkg.peerDependencies.openclaw).toBe(">=2026.9.3");
    expect(pkg.openclaw.compat.pluginApi).toBe(">=2026.9.3");
    expect(pkg.openclaw.compat.minGatewayVersion).toBe("2026.9.3");
    expect(pkg.peerDependencies.openclaw).not.toMatch("<=");
    expect(pkg.openclaw.compat.pluginApi).not.toMatch("<=");
    expect(pkg.files).toEqual(["lib", "openclaw.plugin.json", "README.md", "skills", "LICENSE"]);
  });
});
