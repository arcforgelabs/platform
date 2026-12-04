#!/usr/bin/env node
// Credential-free, real Git boundary proof for the Platform service adapter.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

const provisioner = fileURLToPath(new URL("../pr-lib/worktree-provision.mjs", import.meta.url));
const realGit = spawnSync("/bin/sh", ["-c", "command -v git"], { encoding: "utf8" }).stdout.trim();
assert.ok(path.isAbsolute(realGit));
const shimSource = String.raw`#!/usr/bin/env node
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const args = process.argv.slice(2);
fs.appendFileSync(process.env.PR_TEST_LOG, JSON.stringify({ cwd: process.cwd(), args }) + "\n");
const add = args.includes("worktree") && args.includes("add");
const destination = add ? args[args.indexOf("--") + 1] : "";
if (add && process.env.PR_TEST_MODE === "fail-add") {
  fs.writeFileSync(path.join(destination, "partial"), "retained");
  process.exit(1);
}
if (args.includes("read-tree") && process.env.PR_TEST_MODE === "fail-materialize") {
  fs.writeFileSync(path.join(process.cwd(), "partial"), "retained");
  process.exit(1);
}
const result = spawnSync(process.env.PR_TEST_REAL_GIT, args, { stdio: "inherit" });
if (add && result.status === 0) {
  if (process.env.PR_TEST_MODE === "foreign-before-materialize") fs.writeFileSync(path.join(destination, "tracked.txt"), "foreign file");
  const git = (...a) => {
    const r = spawnSync(process.env.PR_TEST_REAL_GIT, ["-C", process.env.PR_TEST_ROOT, ...a]);
    if (r.status !== 0) process.exit(99);
  };
  if (process.env.PR_TEST_MODE === "lose-lock") git("update-ref", "refs/openclaw/pr-operation-locks/7", process.env.PR_TEST_SEED);
  if (process.env.PR_TEST_MODE === "move-seed") git("update-ref", "refs/heads/temp/pr-7", process.env.PR_TEST_OTHER);
  if (process.env.PR_TEST_MODE === "swap-parent") {
    const parent = path.join(process.env.PR_TEST_ROOT, ".worktrees");
    fs.renameSync(parent, parent + "-retained");
    fs.mkdirSync(parent);
  }
  if (process.env.PR_TEST_MODE === "swap-destination") {
    fs.renameSync(destination, destination + "-retained");
    fs.mkdirSync(destination);
    fs.writeFileSync(path.join(destination, "foreign"), "untouched");
  }
}
process.exit(result.status ?? 1);
`;

function fixture(t, mode = "") {
  const scratch = fs.mkdtempSync(path.join(os.tmpdir(), "platform-pr-provision-"));
  t.after(() => fs.rmSync(scratch, { recursive: true, force: true }));
  const root = path.join(scratch, "repo");
  fs.mkdirSync(root);
  const env = {
    PATH: process.env.PATH, HOME: scratch, LC_ALL: "C", TZ: "UTC",
    GIT_CONFIG_NOSYSTEM: "1", GIT_CONFIG_GLOBAL: os.devNull,
    GIT_TERMINAL_PROMPT: "0", GIT_NO_LAZY_FETCH: "1",
    PR_TEST_ROOT: root, PR_TEST_REAL_GIT: realGit,
    PR_TEST_LOG: path.join(scratch, "git.log"), PR_TEST_MODE: mode,
  };
  function git(...args) {
    const r = spawnSync(realGit, ["-C", root, ...args], { env, encoding: "utf8" });
    assert.equal(r.status, 0, r.stderr);
    return r.stdout.replace(/\n$/, "");
  }
  git("init", "-b", "main", "--object-format=" + (mode === "sha256" ? "sha256" : "sha1"));
  git("config", "user.name", "Fixture");
  git("config", "user.email", "fixture@example.invalid");
  fs.writeFileSync(path.join(root, "tracked.txt"), "safe source\n");
  fs.writeFileSync(path.join(root, ".gitattributes"), "tracked.txt filter=fixture\n");
  git("add", ".");
  git("commit", "-m", "base");
  const seed = git("rev-parse", "HEAD");
  git("commit", "--allow-empty", "-m", "other");
  const other = git("rev-parse", "HEAD");
  git("branch", "temp/pr-7", seed);
  const owner = spawnSync(realGit, ["-C", root, "hash-object", "-w", "--stdin"], {
    env, input: "fixture shell owner\n", encoding: "utf8",
  }).stdout.trim();
  const lock = "refs/openclaw/pr-operation-locks/7";
  git("update-ref", lock, owner);
  const shim = path.join(scratch, "selected-git");
  fs.writeFileSync(shim, shimSource, { mode: 0o700 });
  Object.assign(env, { OPENCLAW_PR_GIT: shim, PR_TEST_SEED: seed, PR_TEST_OTHER: other });
  const destination = path.join(root, ".worktrees", "pr-7");
  const args = [root, "7", seed, lock, owner];
  function invoke(argv = args) {
    return spawnSync(process.execPath, [provisioner, ...argv], { env, encoding: "utf8", timeout: 30_000 });
  }
  function success(result = invoke()) { assert.equal(result.status, 0, result.stderr); }
  function failure(result = invoke()) { assert.equal(result.status, 1, result.stderr); return result; }
  return { scratch, root, env, git, seed, other, owner, lock, destination, args, invoke, success, failure, shim };
}

test("native CLI provisions exact branch and seed through selected Git without executing hooks/filters", (t) => {
  const f = fixture(t);
  const marker = path.join(f.scratch, "executed");
  const hook = path.join(f.root, ".git", "hooks", "post-checkout");
  fs.writeFileSync(hook, '#!/bin/sh\ntouch "' + marker + '"\n', { mode: 0o700 });
  f.git("config", "filter.fixture.smudge", 'touch "' + marker + '"; cat');
  f.git("config", "filter.fixture.process", 'touch "' + marker + '"; exit 1');
  f.git("config", "filter.fixture.required", "true");
  f.success();
  assert.equal(fs.readFileSync(path.join(f.destination, "tracked.txt"), "utf8"), "safe source\n");
  assert.equal(f.git("-C", f.destination, "symbolic-ref", "HEAD"), "refs/heads/temp/pr-7");
  assert.equal(f.git("-C", f.destination, "rev-parse", "HEAD"), f.seed);
  assert.equal(f.git("-c", "filter.fixture.process=", "-c", "filter.fixture.required=false", "-C", f.destination, "status", "--porcelain"), "");
  assert.equal(f.git("rev-parse", f.lock), f.owner);
  assert.equal(fs.existsSync(marker), false);
  assert.equal(fs.existsSync(path.join(f.root, "node_modules")), false);
  assert.equal(fs.existsSync(path.join(f.root, ".local")), false);
  const calls = fs.readFileSync(f.env.PR_TEST_LOG, "utf8").trim().split("\n").map(JSON.parse);
  assert.ok(calls.some(({ args }) => args.includes("for-each-ref") && args.includes("--format=%(refname) %(objectname) %(symref)")));
  assert.ok(calls.some(({ args }) => args.includes("worktree") && args.includes("add")));
});

test("GIT_EXEC fallback and operator-provisioned symlink parent remain supported", (t) => {
  const f = fixture(t);
  delete f.env.OPENCLAW_PR_GIT;
  f.env.GIT_EXEC = f.shim;
  const external = path.join(f.scratch, "operator-worktrees");
  fs.mkdirSync(external);
  fs.symlinkSync(external, path.join(f.root, ".worktrees"), "dir");
  f.success();
  assert.equal(fs.realpathSync(f.destination), path.join(external, "pr-7"));
  assert.equal(fs.readFileSync(path.join(f.destination, "tracked.txt"), "utf8"), "safe source\n");
});

for (const [name, mutate] of [
  ["missing argument", (a) => a.slice(0, 4)],
  ["extra argument", (a) => [...a, "extra"]],
  ["noncanonical PR", (a) => [a[0], "07", ...a.slice(2)]],
  ["path PR", (a) => [a[0], "../7", ...a.slice(2)]],
  ["abbreviated seed", (a) => [a[0], a[1], a[2].slice(0, 12), ...a.slice(3)]],
  ["uppercase owner", (a) => [...a.slice(0, 4), "A".repeat(40)]],
  ["wrong lock namespace", (a) => [...a.slice(0, 3), "refs/platform/pr/7", a[4]]],
]) test("rejects " + name + " before effects", (t) => {
  const f = fixture(t);
  f.failure(f.invoke(mutate(f.args)));
  assert.equal(fs.existsSync(path.join(f.root, ".worktrees")), false);
});

for (const mode of ["missing", "successor", "symbolic", "damaged"]) test("rejects " + mode + " lock without effects", (t) => {
  const f = fixture(t);
  if (mode === "missing") f.git("update-ref", "-d", f.lock);
  if (mode === "successor") f.git("update-ref", f.lock, f.seed);
  if (mode === "symbolic") f.git("symbolic-ref", f.lock, "refs/heads/main");
  if (mode === "damaged") fs.writeFileSync(path.join(f.root, ".git", f.lock), "broken\n");
  f.failure();
  assert.equal(fs.existsSync(path.join(f.root, ".worktrees")), false);
});

for (const mode of ["missing", "moved", "symbolic"]) test("rejects " + mode + " seed", (t) => {
  const f = fixture(t);
  if (mode === "missing") f.git("branch", "-D", "temp/pr-7");
  if (mode === "moved") f.git("update-ref", "refs/heads/temp/pr-7", f.other);
  if (mode === "symbolic") f.git("symbolic-ref", "refs/heads/temp/pr-7", "refs/heads/main");
  f.failure();
  assert.equal(fs.existsSync(path.join(f.root, ".worktrees")), false);
});

test("rejects linked checkout as canonical owner", (t) => {
  const f = fixture(t);
  const linked = path.join(f.scratch, "linked");
  f.git("worktree", "add", "--detach", linked, f.seed);
  f.failure(f.invoke([linked, ...f.args.slice(1)]));
  assert.equal(fs.existsSync(path.join(linked, ".worktrees")), false);
});

for (const kind of ["empty directory", "foreign directory", "file", "dangling symlink", "registered checkout", "missing registered checkout", "damaged admin", "dangling parent"]) test("never adopts or replaces " + kind, (t) => {
  const f = fixture(t);
  if (kind === "dangling parent") {
    fs.symlinkSync(path.join(f.scratch, "absent"), path.join(f.root, ".worktrees"));
  } else {
    fs.mkdirSync(path.dirname(f.destination));
    if (kind.includes("registered checkout")) {
      f.git("worktree", "add", f.destination, "temp/pr-7");
      if (kind === "missing registered checkout") fs.rmSync(f.destination, { recursive: true });
    } else if (kind === "damaged admin") {
      const admin = path.join(f.root, ".git", "worktrees", "broken");
      fs.mkdirSync(admin, { recursive: true });
      fs.writeFileSync(path.join(admin, "HEAD"), "unknown state\n");
    } else if (kind === "file") fs.writeFileSync(f.destination, "foreign");
    else if (kind === "dangling symlink") fs.symlinkSync(path.join(f.scratch, "absent"), f.destination);
    else {
      fs.mkdirSync(f.destination);
      if (kind === "foreign directory") fs.writeFileSync(path.join(f.destination, "foreign"), "preserved");
    }
  }
  const before = fs.lstatSync(kind === "dangling parent" ? path.dirname(f.destination) : kind === "missing registered checkout" || kind === "damaged admin" ? path.dirname(f.destination) : f.destination);
  f.failure();
  const after = fs.lstatSync(kind === "dangling parent" ? path.dirname(f.destination) : kind === "missing registered checkout" || kind === "damaged admin" ? path.dirname(f.destination) : f.destination);
  assert.equal(after.ino, before.ino);
  assert.equal(f.git("rev-parse", f.lock), f.owner);
  assert.equal(f.git("rev-parse", "refs/heads/temp/pr-7"), f.seed);
  if (kind === "foreign directory") assert.equal(fs.readFileSync(path.join(f.destination, "foreign"), "utf8"), "preserved");
});

for (const mode of ["fail-add", "fail-materialize", "foreign-before-materialize", "lose-lock", "move-seed", "swap-parent", "swap-destination"]) test("retains partial/uncertain state on " + mode, (t) => {
  const f = fixture(t, mode);
  const result = f.failure();
  assert.match(result.stderr, /retain/);
  if (mode === "fail-add" || mode === "fail-materialize") assert.equal(fs.readFileSync(path.join(f.destination, "partial"), "utf8"), "retained");
  else if (mode === "foreign-before-materialize") assert.equal(fs.readFileSync(path.join(f.destination, "tracked.txt"), "utf8"), "foreign file");
  else if (mode === "swap-parent") assert.ok(fs.existsSync(path.join(f.root, ".worktrees-retained", "pr-7", ".git")));
  else if (mode === "swap-destination") {
    assert.equal(fs.readFileSync(path.join(f.destination, "foreign"), "utf8"), "untouched");
    assert.ok(fs.existsSync(f.destination + "-retained/.git"));
  } else assert.ok(fs.existsSync(path.join(f.destination, ".git")));
  assert.equal(f.git("rev-parse", f.lock), mode === "lose-lock" ? f.seed : f.owner);
  assert.equal(f.git("rev-parse", "refs/heads/temp/pr-7"), mode === "move-seed" ? f.other : f.seed);
  if (mode === "fail-add") f.failure(); // A later run cannot adopt our old reservation.
});


test("supports native SHA-256 seed and owner identities", (t) => {
  const f = fixture(t, "sha256");
  assert.equal(f.seed.length, 64);
  assert.equal(f.owner.length, 64);
  f.success();
  assert.equal(f.git("-C", f.destination, "rev-parse", "HEAD"), f.seed);
});

test("destination-conditional filters cannot execute contributor source", (t) => {
  const f = fixture(t);
  const marker = path.join(f.scratch, "conditional-executed");
  const config = path.join(f.scratch, "conditional.config");
  fs.writeFileSync(config, '[filter "fixture"]\n process = touch "' + marker + '"; exit 1\n required = true\n');
  f.git("config", "includeIf.onbranch:temp/pr-7.path", config);
  f.success();
  assert.equal(fs.existsSync(marker), false);
  assert.equal(fs.readFileSync(path.join(f.destination, "tracked.txt"), "utf8"), "safe source\n");
});

test("a refused selected Git route never falls back to another executable", (t) => {
  const f = fixture(t);
  f.env.OPENCLAW_PR_GIT = path.join(f.scratch, "missing-git");
  f.env.GIT_EXEC = realGit;
  f.failure();
  assert.equal(fs.existsSync(path.join(f.root, ".worktrees")), false);
});


test("fails closed on filter names that cannot be safely overridden with -c", (t) => {
  const f = fixture(t);
  f.git("config", "filter.unsafe=name.smudge", "exit 1");
  f.failure();
  assert.ok(fs.existsSync(path.join(f.destination, ".git")));
  assert.equal(fs.existsSync(path.join(f.destination, "tracked.txt")), false);
});
