import { createHash } from "node:crypto";
import { readFile, rename, writeFile } from "node:fs/promises";
import { join } from "node:path";
import type { Box } from "./service.js";
import { ConsoleError, type ConsoleClient } from "./tickets.js";

type Rpc = (method: "templates.add.plan" | "templates.add.apply", params: unknown) => Promise<Record<string, unknown>>;
type Setup = {
  state: "pending" | "review" | "approved" | "applying" | "installed" | "complete" | "blocked";
  template?: { ref: string; version: string };
  agent_id?: string;
  review_id?: string;
  wanted_version?: number;
};
type Plugin = {
  actionId: string; pluginId: string; ownerAction: string; source: string;
  ref?: string; path?: string; version?: string; integrity?: string; digest?: string;
  declaredCapabilities?: unknown; capabilityGrants: unknown; capabilityGrantsByPluginId: unknown;
  reviewToken: string; riskWarning?: string;
};
type Skill = { actionId: string; source: "bundled" | "clawhub"; reviewToken: string; riskWarning: string;
  path?: string; digest?: string; ref?: string; version?: string; integrity?: string };
type Plan = {
  target?: { agentId?: string };
  operation: string;
  planIntegrity: string;
  actions: { id: string; kind: string; action: string; effect?: { type?: string; destination?: string } }[];
  pluginReviews: Plugin[];
  skillReviews: Skill[];
  trustWarning?: string;
  riskAcknowledgementRequired?: boolean;
  blockers?: { message: string }[];
  capabilities?: { id: string; kind: string; action: string; reason: string }[];
  scheduledJobs?: unknown;
  reviewFiles?: { path: string; workspacePaths?: string[] }[];
};
type Receipt = { id: string; agentId: string; result: "installed" | "partial" };

const path = "/api/connector/setup";
const coordinate = /^@[a-z0-9][a-z0-9._-]{0,63}\/[a-z0-9][a-z0-9._-]{0,100}$/;
const version = /^\d+\.\d+\.\d+(?:-[\da-z.-]+)?(?:\+[\da-z.-]+)?$/i;
const agent = /^order-[a-f0-9-]{36}$/;
const planDigest = /^sha256:[a-f0-9]{64}$/;
const send = (client: ConsoleClient, value: unknown) => client.request("POST", path, value);

function reviewDetails(setup: Setup, plan: Plan) {
  const files = new Set(plan.reviewFiles?.flatMap((file) => file.workspacePaths?.length ? file.workspacePaths : [file.path]));
  for (const action of plan.actions) {
    if (action.effect?.type === "workspace-file" && action.effect.destination) files.add(action.effect.destination);
  }
  return {
    template: setup.template,
    files: [...files],
    actions: plan.actions.map(({ id, kind, action }) => ({ id, kind, action })),
    plugins: plan.pluginReviews.map(({ pluginId, ownerAction, source, ref, path, version, integrity, digest, declaredCapabilities, capabilityGrantsByPluginId, riskWarning }) =>
      ({ pluginId, ownerAction, source, ref, path, version, integrity, digest, declaredCapabilities, capabilityGrantsByPluginId, riskWarning })),
    skillWarnings: plan.skillReviews.map(({ source, ref, path, digest, version, integrity, riskWarning }) => ({ source, ref, path, digest, version, integrity, riskWarning })),
    capabilities: plan.capabilities,
    scheduledJobs: plan.scheduledJobs,
    trustWarning: plan.trustWarning,
  };
}

// Runs before normal sync. Only the native Gateway installs the package.
// Profile settings flow through the ordinary wanted state after install.
export async function orderHandoff(client: ConsoleClient, box: Box, stateDir: string, rpc: Rpc): Promise<Setup | undefined> {
  let setup: Setup | null;
  try {
    setup = await client.request("GET", path);
  } catch (error) {
    // A connector can update before the Worker exposes the setup route.
    if (error instanceof ConsoleError && error.status === 404) return;
    throw error;
  }
  if (!setup?.template) return setup ?? undefined;
  const { template, agent_id: agentId, state } = setup;
  if (!agentId || !agent.test(agentId) || !coordinate.test(template.ref) || template.version.length > 64 || !version.test(template.version))
    throw new Error("Invalid order setup coordinates.");

  const file = join(stateDir, "connector-order-setup.json");
  if (state === "applying") {
    const receipt = await readFile(file, "utf8").then((text) => JSON.parse(text) as Receipt, () => undefined);
    if (receipt && receipt.agentId === agentId && receipt.id === setup.review_id) {
      await send(client, { action: "installed", id: receipt.id, ...(receipt.result === "partial" && { issue: "partial" }) });
    } else {
      // A lost native response has an unknown effect. Never add it twice.
      await send(client, { action: "blocked", issue: "interrupted" });
    }
    return { ...setup, state: "applying" };
  }
  if (state !== "pending" && state !== "approved") return setup;

  const source = { packageName: template.ref, version: template.version };
  const plan = await rpc("templates.add.plan", { source, agentId }) as unknown as Plan;
  if (plan.operation !== "add" || plan.target?.agentId !== agentId || !planDigest.test(plan.planIntegrity) ||
      !Array.isArray(plan.actions) || !Array.isArray(plan.pluginReviews) || !Array.isArray(plan.skillReviews))
    throw new Error("The Gateway did not return a native Add review.");
  if (plan.blockers?.length) {
    await send(client, { action: "blocked", issue: "native-blocked" });
    return { ...setup, state: "blocked" };
  }
  const details = reviewDetails(setup, plan);
  const id = `sha256:${createHash("sha256").update(JSON.stringify([plan.planIntegrity, details])).digest("hex")}`;
  if (state === "pending" || setup.review_id !== id) {
    await send(client, { action: "review", id, details });
    return { ...setup, state: "review" };
  }
  if (box.read().agents?.entries?.[agentId]) {
    await send(client, { action: "blocked", issue: "interrupted" });
    return { ...setup, state: "blocked" };
  }
  const result = await send(client, { action: "claim", id });
  if (!result?.claimed) return { ...setup, state: "applying" };
  const applied = await rpc("templates.add.apply", {
    source, agentId, planIntegrity: plan.planIntegrity,
    ...(plan.riskAcknowledgementRequired && { acknowledgeClawHubRisk: true }),
    acknowledgeCapabilities: plan.pluginReviews.filter((plugin) => plugin.ownerAction === "install").map((plugin) => ({
      actionId: plugin.actionId, pluginId: plugin.pluginId, reviewToken: plugin.reviewToken,
      capabilityGrants: plugin.capabilityGrants, capabilityGrantsByPluginId: plugin.capabilityGrantsByPluginId,
      ...(plugin.riskWarning && { acknowledgeRiskWarning: true }),
    })),
    acknowledgeSkillWarnings: plan.skillReviews.map((skill) => ({
      actionId: skill.actionId, reviewToken: skill.reviewToken, acknowledgeRiskWarning: true,
      ...(skill.source === "bundled" ? { source: skill.source, path: skill.path, digest: skill.digest } : { source: skill.source, ref: skill.ref }),
    })),
  });
  if (applied.agentId !== agentId || (applied.status !== "complete" && !(applied.status === "partial" && applied.agentRetained)))
    throw new Error("Native Add did not confirm installation.");
  const receipt: Receipt = { id, agentId, result: applied.status === "complete" ? "installed" : "partial" };
  await writeFile(`${file}.tmp`, JSON.stringify(receipt), { mode: 0o600 });
  await rename(`${file}.tmp`, file);
  await send(client, { action: "installed", id, ...(receipt.result === "partial" && { issue: "partial" }) });
  return { ...setup, state: "applying" };
}

export async function confirmOrderHandoff(client: ConsoleClient, setup: Setup | undefined) {
  if (setup?.state === "installed" && setup.wanted_version) await send(client, { action: "complete" });
}
