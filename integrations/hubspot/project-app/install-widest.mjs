#!/usr/bin/env node
// Upload and install the static-auth HubSpot project app with the widest scope
// set the portal accepts. Static auth takes required scopes only, and one scope
// the portal will not grant fails the whole install with a generic error in
// the browser. This script tries the scope tiers widest first, installs through
// the CLI (which prints HubSpot's real error), and stops at the first tier that
// installs. It uses the HubSpot CLI with --use-env (the key is only in the
// environment, HUBSPOT_ACCOUNT_ID and HUBSPOT_PERSONAL_ACCESS_KEY); it never
// reads, prints or stores a key.
//
// Usage, from the folder that holds the project folder:
//   node install-widest.mjs connector
import { spawnSync } from "node:child_process";
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const CLI = ["-y", "-p", "@hubspot/cli@8.19.0", "hs"];
const rw = (b) => [`${b}.read`, `${b}.write`];

// Original set the box plugin needs for call follow-ups.
const MIN = [
  "oauth", ...rw("crm.objects.contacts"), ...rw("crm.objects.companies"), ...rw("crm.objects.deals"),
  "tickets", "crm.objects.owners.read", "crm.extensions_calling_transcripts.read",
];
const CORE = [
  "oauth", ...rw("crm.objects.contacts"), ...rw("crm.objects.companies"), ...rw("crm.objects.deals"),
  ...rw("crm.objects.tickets"), "crm.objects.owners.read", "crm.extensions_calling_transcripts.read",
  "crm.schemas.contacts.read", "crm.schemas.companies.read", "crm.schemas.deals.read",
];
const MID = [
  ...CORE, ...rw("crm.lists"), "crm.import", "crm.export",
  ...rw("crm.objects.line_items"), ...rw("crm.objects.quotes"), ...rw("crm.objects.marketing_events"),
  "crm.objects.users.read", "crm.schemas.line_items.read", "crm.schemas.quotes.read",
  "files.read", "files.write", "forms", "forms-uploaded-files", "sales-email-read",
  "settings.users.read", "settings.users.teams.read", "settings.currencies.read",
  "conversations.read", "conversations.write", "tax_rates.read",
];
const WIDE = [
  ...MID, "crm.schemas.contacts.write", "crm.schemas.companies.write", "crm.schemas.deals.write",
  "files.delete", "crm.objects.users.write", "settings.users.write", "settings.users.teams.write",
  "settings.currencies.write", "communication_preferences.read", "communication_preferences.write",
  ...rw("crm.objects.carts"), ...rw("crm.objects.orders"), "crm.objects.invoices.read",
  "crm.objects.subscriptions.read", ...rw("crm.pipelines.orders"), "crm.schemas.carts.read",
  "crm.schemas.orders.read", "crm.schemas.invoices.read", "crm.schemas.subscriptions.read",
];
export const TIERS = [["wide", WIDE], ["mid", MID], ["core", CORE], ["min", MIN]];

function run(args, cwd) {
  const r = spawnSync("npx", [...CLI, ...args], { cwd, encoding: "utf8", shell: process.platform === "win32" });
  const out = `${r.stdout ?? ""}${r.stderr ?? ""}`;
  return { ok: r.status === 0, out };
}

function main() {
  const src = resolve(process.argv[2] ?? "connector");
  const meta = join("src", "app", "app-hsmeta.json");
  const app = JSON.parse(readFileSync(join(src, meta), "utf8"));
  const email = process.env.HUBSPOT_SUPPORT_EMAIL?.trim();
  if (!email) throw Error("Set HUBSPOT_SUPPORT_EMAIL to the approved support address.");
  app.config.support.supportEmail = email;
  for (const [name, scopes] of TIERS) {
    const dir = mkdtempSync(join(tmpdir(), `hs-${name}-`));
    try {
      cpSync(src, dir, { recursive: true });
      app.config.auth.requiredScopes = [...new Set(scopes)];
      writeFileSync(join(dir, meta), `${JSON.stringify(app, null, 2)}\n`);
      console.log(`\n== tier ${name}: ${app.config.auth.requiredScopes.length} scopes: upload`);
      const up = run(["project", "upload", "--use-env", "--force", "-m", `scope tier ${name}`], dir);
      if (!up.ok) {
        console.log(up.out.trim().split("\n").slice(-25).join("\n"));
        console.log(`== tier ${name}: upload failed. Stopping: report the lines above.`);
        process.exit(1);
      }
      console.log(`== tier ${name}: install`);
      const ins = run(["project", "install-app", "--use-env", "--force"], dir);
      console.log(ins.out.trim().split("\n").slice(-25).join("\n"));
      if (ins.ok) {
        console.log(`\nINSTALLED with tier ${name} (${app.config.auth.requiredScopes.length} scopes).`);
        return;
      }
      console.log(`== tier ${name}: install refused; trying the next tier.`);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  }
  console.log("\nNo tier installed: the cause is not a scope. Report the lines above.");
  process.exit(1);
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("install-widest.mjs")) main();
