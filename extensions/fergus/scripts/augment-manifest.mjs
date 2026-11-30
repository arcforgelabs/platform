import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const manifestPath = join(root, "openclaw.plugin.json");
const manifest = JSON.parse(readFileSync(manifestPath, "utf8"));
const packagePath = join(root, "package.json");
const packageJson = JSON.parse(readFileSync(packagePath, "utf8"));

const tools = manifest.contracts?.tools ?? [];
manifest.toolMetadata = Object.fromEntries(
  tools.map((name) => [
    name,
    {
      profiles: ["coding", "full"],
      replaySafe: name === "fergus_status",
      sideEffecting: name !== "fergus_status",
    },
  ]),
);

manifest.skills = ["./skills"];
manifest.configContracts = {
  secretInputs: {
    paths: [
      {
        path: "apiToken",
        ownerKind: "capability",
        expected: "string",
      },
    ],
  },
};
manifest.configGroups = [
  {id: "connection", title: "Connection", order: 10, properties: ["apiToken"]},
  {
    id: "advanced",
    title: "Advanced",
    order: 20,
    properties: ["companyId", "maxRequestsPerMinute", "timezone"],
  },
];
manifest.uiHints = {
  apiToken: {
    label: "Fergus Personal Access Token",
    sensitive: true,
    help: "Company Personal Access Token from Fergus account settings. Save it in Settings → Secrets, then link the stored secret here. Never paste the token into chat.",
  },
  companyId: {
    advanced: true,
    label: "Company ID",
    help: "Optional company guid from GET /company. When set, fergus_status verifies it matches the token's company.",
  },
  maxRequestsPerMinute: {
    advanced: true,
    label: "Max requests per minute",
    help: "Local governor cap. Default 80, hard-capped at Fergus's 100 requests per minute per company.",
  },
  timezone: {
    advanced: true,
    label: "Timezone",
    help: "IANA timezone for this company. Optional; no regional default. Use timestamps with explicit UTC offsets.",
  },
};

writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);

packageJson.files = ["lib", "openclaw.plugin.json", "README.md", "skills", "LICENSE"];
writeFileSync(packagePath, `${JSON.stringify(packageJson, null, 2)}\n`);
