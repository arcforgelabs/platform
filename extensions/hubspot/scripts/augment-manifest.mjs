import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const manifestPath = join(root, "openclaw.plugin.json");
const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));

manifest.skills = ["./skills"];
manifest.configContracts = {
  secretInputs: {
    paths: [
      {
        path: "accessToken",
        ownerKind: "capability",
        expected: "string",
      },
      {
        path: "webhook.clientSecret",
        ownerKind: "capability",
        expected: "string",
      },
    ],
  },
};
const toolNames = Array.isArray(manifest.contracts?.tools) ? manifest.contracts.tools : [];
manifest.toolMetadata = Object.fromEntries(
  toolNames.map((name) => [name, { profiles: ["coding", "messaging"] }]),
);

manifest.uiHints = {
  accessToken: {
    label: "Private app access token",
    sensitive: true,
    help: "HubSpot private app token. Store it as a SecretRef; never paste it into chat, git, or shell history.",
  },
  portalId: {
    label: "Portal ID",
    help: "Optional HubSpot portal ID. Digits only; used as operator context, not a second credential.",
  },
  timezone: {
    label: "Timezone",
    help: "IANA timezone for this portal. Optional; no regional default.",
  },
  "webhook.clientSecret": {
    label: "Webhook client secret",
    sensitive: true,
    help: "The HubSpot app client secret that signs webhooks. Store it as a SecretRef.",
  },
  "webhook.publicUrl": {
    label: "Webhook public origin",
    help: "The public HTTPS origin HubSpot calls; the receiver path is /hubspot/webhook.",
  },
  "webhook.agentId": {
    label: "Follow-up agent",
    help: "The agent that reads each new call or note and makes HubSpot tasks.",
  },
};

writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
