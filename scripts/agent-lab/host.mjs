import { createPrivateKey, createPublicKey } from "node:crypto";
import { readFileSync } from "node:fs";
import { join, basename } from "node:path";
import { withInventory } from "./lib/index.js";

// Only the three synthetic systemd units load this entry. The broker serialises
// each call and supplies authority separately from the gateway RPC.
const home = process.env.HOME;
const host = basename(home).replace(/^arc-agent-lab-/, "");
const agents = [{ agentId: host, upstreamAgentId: "main" }];
if (host === "bef456") agents.push({ agentId: "bnv789", upstreamAgentId: "bnv789" });
const read = (file) => readFileSync(join(home, file), "utf8");
export default withInventory({
  verifiedRequests: true,
  verifiedAtomicRoot: true,
  async resolve(client) {
    if (!["bbc123", "bef456", "bst234"].includes(host) || client.browserOrigin || client.invalidated) return null;
    const raw = read("inventory.request");
    const { binding, device, expiresAt, approved, enrollmentRevision } = JSON.parse(raw);
    const signingKey = createPrivateKey(read("inventory.pem"));
    const enrolledKey = createPublicKey(signingKey).export({ format: "jwk" }).x;
    const signal = client.connectionSignal;
    if (
      !signal ||
      !device ||
      client.connect.device?.id !== device ||
      client.connect.client.id !== "cli" ||
      client.connect.role !== "operator" ||
      binding.accountId !== (host === "bst234" ? "c235hc" : "c7k2mq") ||
      binding.gatewayId !== host ||
      binding.computerId !== host ||
      binding.generation !== 1
    )
      return null;
    function assertCurrent() {
      if (
        signal.aborted ||
        client.invalidated ||
        !Number.isSafeInteger(expiresAt) ||
        Date.now() >= expiresAt ||
        read("inventory.request") !== raw
      )
        throw Error("Inactive lab request");
    }
    assertCurrent();
    return {
      binding,
      signal,
      signingKey,
      current() {
        assertCurrent();
        return {
          ...binding,
          expiresAt,
          online: true,
          agents,
          enrolledKey,
          capabilities: ["discover", "agent.open", ...(approved ? ["agent.edit"] : [])],
          verified: ["agents.list", "profile.read", "plugins.list", "skills.status", ...(approved ? [approved.action] : [])],
        };
      },
      currentEnrollment() {
        assertCurrent();
        return enrollmentRevision ? { revision: enrollmentRevision, expiresAt } : null;
      },
      dispatch(id) {
        assertCurrent();
        if (!approved || id !== approved.operationId || !enrollmentRevision) return null;
        return {
          approved,
          enrollmentRevision,
          writable: true,
          healthRevision: approved.healthRevision,
          assertCurrent,
        };
      },
    };
  },
});
