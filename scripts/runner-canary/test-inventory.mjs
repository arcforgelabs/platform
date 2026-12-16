import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

// Evaluate the stack's inventory and first hard precondition directly. No
// provider, network, production inventory, state or credentials are used.
const root = mkdtempSync(join(tmpdir(), "pilot-inventory-"));
const cwd = join(root, "tofu", "customers");
const read = name => readFileSync(new URL("../../tofu/customers/" + name, import.meta.url), "utf8");
const main = read("main.tf");
const vars = read("variables.tf");
const access = { account: "cggeyr", slot: "bgav8q", grant: "a12170db-2a1a-414b-8b88-96a48d72b2c1" };
function plan(workspace, input, allowed) {
  const env = { PATH: process.env.PATH, SystemRoot: process.env.SystemRoot || "", TF_VAR_linode_token: "fixture", TF_VAR_tailscale_oauth_client: "fixture", TF_WORKSPACE: workspace };
  if (input) env.TF_VAR_runner_canary_access = JSON.stringify(input);
  try {
    const result = execFileSync("tofu", ["plan", "-input=false", "-lock=false", "-no-color"],
      { cwd, env, encoding: "utf8", stdio: "pipe" });
    assert.ok(allowed, "unexpected plan success");
    assert.match(result, /b12345/);
    if (input) assert.match(result, /bgav8q/);
    else assert.doesNotMatch(result, /bgav8q/);
  } catch (e) {
    if (allowed || !e.stderr) throw e;
    assert.match(e.stderr, /The pilot needs a new account and slot/);
  }
}
try {
  mkdirSync(cwd, { recursive: true });
  const customers = join(root, "customers");
  mkdirSync(customers);
  const existing = join(customers, "c12345.yaml");
  writeFileSync(existing, "boxes:\n  b12345: {}\n");
  const names = ["customers_dir", "runner_canary_access", "linode_token", "tailscale_oauth_client"];
  const declarations = names.map(name => {
    const head = 'variable "' + name + '" {';
    return head + vars.split(head)[1].split("\n}")[0] + "\n}";
  }).join("\n");
  writeFileSync(join(cwd, "main.tf"), declarations + "\n" + main.split("  # One state for each box")[0]
    + '}\noutput "inventory" {\n  value = keys(local.boxes)\n'
    + main.slice(main.indexOf("    precondition {"), main.indexOf("    precondition {", main.indexOf("    precondition {") + 1))
    + "}\n");
  plan("default", null, true);
  writeFileSync(join(cwd, "pilot_override.tf"), read("runner-canary-credentials.tfoverride"));
  plan("box-bgav8q", access, true);
  plan("default", access, false);
  plan("box-b12345", access, false);
  plan("box-bgav8q", null, false);
  for (const key of Object.keys(access)) plan("box-bgav8q", { ...access, [key]: "different" }, false);
  for (const section of ["boxes", "removed"]) {
    writeFileSync(existing, section + ":\n  bgav8q: {}\n");
    plan("box-bgav8q", access, false);
  }
  writeFileSync(existing, "boxes:\n  b12345: {}\n");
  writeFileSync(join(customers, "cggeyr.yaml"), "boxes: {}\n");
  plan("box-bgav8q", access, false);
  console.log("Pilot inventory and rejection checks passed");
} finally {
  rmSync(root, { recursive: true, force: true });
}
