#!/usr/bin/env node
// Platform service adaptation of upstream worktree-provision.mts (7433a587).
// Platform has no runtime worktree registry/database. Keep the native Git path,
// the existing shell owner's predicate, and sticky recovery state on failure.
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const lockOwner = fileURLToPath(new URL("./operation-lock.sh", import.meta.url));

function provision([rootArg, pr, seed, lockRef, ownerOid, ...extra]) {
  const oid = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
  if (!rootArg || !/^[1-9][0-9]*$/.test(pr ?? "") || !oid.test(seed ?? "") ||
      !oid.test(ownerOid ?? "") || lockRef !== `refs/openclaw/pr-operation-locks/${pr}` || extra.length) {
    throw new Error("Usage: worktree-provision.mjs <root> <PR> <seed> <lock-ref> <owner-oid>; invalid provisioning identity.");
  }
  const root = fs.realpathSync(rootArg);
  const env = { ...process.env, GIT_NO_LAZY_FETCH: "1", GIT_TERMINAL_PROMPT: "0" };
  const git = env.OPENCLAW_PR_GIT || env.GIT_EXEC || "git";
  // Mirror host-tools.sh selection in the predicate, including GIT_EXEC fallback.
  env.OPENCLAW_PR_GIT = git;
  function assertAuthority() {
    const checked = spawnSync(process.platform === "win32" ? "bash" : "/bin/bash", [
      "-c", 'source "$1"; pr_operation_lock_owner_is_current "$2" "$3" "$4"',
      "pr-provision-authority", lockOwner, root, lockRef, ownerOid,
    ], { cwd: root, env, encoding: "utf8", timeout: 10_000, stdio: ["ignore", "pipe", "pipe"] });
    if (checked.error || checked.status !== 0) {
      throw new Error("PR operation lock check failed; retain provisioning state for recovery.");
    }
  }
  function run(cwd, args, { effect = false, configs = [], absent = false } = {}) {
    assertAuthority();
    // Checkout must not execute repository hooks, fsmonitor, or contributor code.
    const result = spawnSync(git, ["-c", "core.hooksPath=" + os.devNull, "-c", "core.fsmonitor=false", "-c", "submodule.recurse=false", ...configs, ...args], {
      cwd, env, encoding: "utf8", timeout: effect ? 4 * 60 * 60_000 : 10_000,
      maxBuffer: 16 * 1024 * 1024, stdio: ["ignore", "pipe", "pipe"],
    });
    // Check even when Git failed: failed commands can still leave side effects.
    assertAuthority();
    if (result.error || (result.status !== 0 && !(absent && result.status === 1))) {
      throw new Error("Git provisioning command failed; retain branch, reservation and partial checkout for recovery.");
    }
    return result.stdout;
  }
  const required = (cwd, args) => run(cwd, args).replace(/\n$/, "");
  const common = fs.realpathSync(required(root, ["rev-parse", "--path-format=absolute", "--git-common-dir"]));
  const top = fs.realpathSync(required(root, ["rev-parse", "--path-format=absolute", "--show-toplevel"]));
  if (top !== root || fs.realpathSync(path.dirname(common)) !== root) {
    throw new Error("PR provisioning requires the canonical repository root.");
  }
  const branch = "temp/pr-" + pr;
  const seedRef = "refs/heads/" + branch;
  function assertSeed() {
    const observed = required(root, ["for-each-ref", "--format=%(refname) %(objectname) %(objecttype) %(symref)", "--", seedRef]);
    if (observed !== seedRef + " " + seed + " commit " || required(root, ["rev-parse", "--verify", seedRef + "^{commit}"]) !== seed) {
      throw new Error("PR seed branch moved or is not a direct commit ref; retain native recovery state.");
    }
  }
  assertSeed();
  const parent = path.join(root, ".worktrees");
  let parentIdentity;
  try { parentIdentity = fs.lstatSync(parent); } catch (error) {
    if (error.code !== "ENOENT") throw error;
    assertAuthority();
    fs.mkdirSync(parent);
    assertAuthority();
    parentIdentity = fs.lstatSync(parent);
  }
  // An operator-provisioned parent symlink is supported; a dangling one is not.
  const resolvedParent = fs.realpathSync(parent);
  const parentTarget = fs.statSync(parent);
  if (!parentTarget.isDirectory()) throw new Error("PR worktree parent is not a directory.");
  const destination = path.join(resolvedParent, "pr-" + pr);
  function assertParent() {
    const entry = fs.lstatSync(parent);
    const target = fs.statSync(parent);
    if (entry.dev !== parentIdentity.dev || entry.ino !== parentIdentity.ino ||
        target.dev !== parentTarget.dev || target.ino !== parentTarget.ino ||
        fs.realpathSync(parent) !== resolvedParent) {
      throw new Error("PR worktree parent changed; retain provisioning state.");
    }
  }
  // Git's listing omits damaged admin entries. Inspect backlinks too, before
  // Git can prune/reuse any stale registration. Unknown admin state fails closed.
  const adminRoot = path.join(common, "worktrees");
  let admins = [];
  try { admins = fs.readdirSync(adminRoot); } catch (error) {
    if (error.code !== "ENOENT") throw error;
  }
  for (const admin of admins) {
    const entry = path.join(adminRoot, admin);
    if (!fs.lstatSync(entry).isDirectory()) throw new Error("Unknown worktree admin state; retain it for recovery.");
    const backlink = fs.readFileSync(path.join(entry, "gitdir"), "utf8").replace(/\n$/, "");
    if (!path.isAbsolute(backlink) || backlink.includes("\0") || backlink.includes("\n")) {
      throw new Error("Damaged worktree backlink; retain it for recovery.");
    }
    const registered = path.resolve(path.dirname(backlink));
    if (registered === destination || registered === path.join(parent, "pr-" + pr)) {
      throw new Error("PR worktree already has an admin registration; refusing adoption or replacement.");
    }
  }
  assertAuthority();
  assertParent();
  assertSeed();
  // Exclusive mkdir rejects existing directories, files and dangling symlinks.
  fs.mkdirSync(destination);
  const reservation = fs.lstatSync(destination);
  function assertReservation() {
    assertAuthority();
    assertParent();
    const current = fs.lstatSync(destination);
    if (!current.isDirectory() || current.dev !== reservation.dev || current.ino !== reservation.ino) {
      throw new Error("PR checkout reservation changed; retain provisioning state.");
    }
    assertSeed();
  }
  assertReservation();
  // Defer materialization until destination-conditional Git configuration can
  // be read. Disable every configured filter command without changing config.
  run(root, ["worktree", "add", "--no-checkout", "--", destination, branch], { effect: true });
  assertReservation();
  const names = run(destination, ["config", "--null", "--name-only", "--get-regexp", "^filter\\..*\\.(clean|smudge|process|required)$"], { absent: true });
  const filters = new Set(names.split("\0").filter(Boolean).map((name) => name.replace(/\.(clean|smudge|process|required)$/, "")));
  // -c separates keys and values at the first equals sign. Do not silently
  // leave an unusually named configured driver executable.
  if ([...filters].some((filter) => /[=\x00-\x1f\x7f]/.test(filter))) {
    throw new Error("Unsupported Git filter identity; retain unmaterialized checkout for recovery.");
  }
  const configs = [...filters].flatMap((filter) => ["-c", filter + ".clean=", "-c", filter + ".smudge=", "-c", filter + ".process=", "-c", filter + ".required=false"]);
  assertReservation();
  run(destination, ["read-tree", "-m", "-u", seed], { effect: true, configs });
  assertReservation();
  if (fs.realpathSync(required(destination, ["rev-parse", "--path-format=absolute", "--show-toplevel"])) !== destination ||
      fs.realpathSync(required(destination, ["rev-parse", "--path-format=absolute", "--git-common-dir"])) !== common ||
      required(destination, ["symbolic-ref", "HEAD"]) !== seedRef ||
      required(destination, ["rev-parse", "--verify", "HEAD"]) !== seed) {
    throw new Error("PR checkout identity changed; retain native recovery state.");
  }
  assertReservation();
  console.error("PR source checkout: Git checkout.");
}

try {
  provision(process.argv.slice(2));
} catch (error) {
  // Do not relay child stderr/configuration, which may contain credential URLs.
  console.error(error instanceof Error ? error.message : "PR provisioning failed.");
  console.error("[pr-worktree-provision] FAILED (exit 1); retain provisioning state for native recovery.");
  process.exitCode = 1;
}
