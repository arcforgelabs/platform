import { GatewayClient } from "/opt/arc-agent-lab/current/npm/node_modules/openclaw/dist/plugin-sdk/gateway-runtime.js";
import { generateKeyPairSync, createPrivateKey, createPublicKey, createHash } from "node:crypto";
import { readFileSync, existsSync, writeFileSync, unlinkSync } from "node:fs";
import { basename } from "node:path";

const { binding, method, query, approved } = JSON.parse(readFileSync(0, "utf8"));
const port = { "arc-agent-lab-bst234": 18953, "arc-agent-lab-bbc123": 18951, "arc-agent-lab-bef456": 18952 }[basename(process.cwd())];
const { gateway } = JSON.parse(readFileSync(".openclaw/openclaw.json", "utf8"));
if (!port || gateway.port !== port) throw Error("Unknown lab");
const keyFile = "inventory-client.pem";
if (!existsSync(keyFile)) {
  const { privateKey } = generateKeyPairSync("ed25519");
  writeFileSync(keyFile, privateKey.export({ type: "pkcs8", format: "pem" }), { mode: 0o600, flag: "wx" });
}
const privateKey = createPrivateKey(readFileSync(keyFile));
const publicKey = createPublicKey(privateKey);
const deviceId = createHash("sha256")
  .update(Buffer.from(publicKey.export({ format: "jwk" }).x, "base64url"))
  .digest("hex");
const deviceIdentity = {
  deviceId,
  privateKeyPem: privateKey.export({ type: "pkcs8", format: "pem" }),
  publicKeyPem: publicKey.export({ type: "spki", format: "pem" }),
};
const lease = "inventory.request";
writeFileSync(
  lease,
  JSON.stringify({
    binding,
    approved,
    device: deviceId,
    enrollmentRevision: query.enrollmentRevision,
    expiresAt: Date.now() + 60000,
  }),
  { mode: 0o600 },
);
let client;
let started = false;
async function requestOnce() {
  // The profile cursor update hot-reloads the plugin. Only a read that
  // encountered an unavailable handler may wait for its replacement.
  for (let attempt = 0; ; attempt++) {
    try {
      return await client.request(method, query);
    } catch (error) {
      if (method !== "arcforge.inventory.read" || attempt >= 12 ||
          !String(error.message).includes("PluginInstanceUnavailableError")) throw error;
      await new Promise(resolve => setTimeout(resolve, 300));
    }
  }
}
try {
  const result = await new Promise((resolve, reject) => {
    client = new GatewayClient({
      url: "ws://127.0.0.1:" + port,
      token: gateway.auth.token,
      deviceIdentity,
      clientName: "cli",
      mode: "cli",
      role: "operator",
      scopes: ["operator.read", "operator.write"],
      sharedStateMode: "read-only",
      onConnectError: reject,
      onHelloOk() {
        if (started) return reject(new Error("Connection replaced"));
        started = true;
        requestOnce().then(resolve, reject);
      },
    });
    client.start();
  });
  console.log(JSON.stringify(result));
} finally {
  client?.stop();
  unlinkSync(lease);
}
