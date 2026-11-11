import assert from "node:assert/strict";
import test from "node:test";
import { applySizeLabel, addLabelsWithinCap } from "./labeler-labels.mjs";

const sizeLabels = ["size: XS", "size: S", "size: M", "size: L", "size: XL"];

function githubError(message, status) {
  return Object.assign(new Error(message), { status });
}

function fixture(labelNames, files) {
  const labels = new Set(labelNames);
  const warnings = [];
  const calls = [];
  const github = {
    rest: {
      issues: {
        async removeLabel({ name }) {
          calls.push(["remove", name]);
          labels.delete(name);
        },
        async addLabels({ labels: added }) {
          calls.push(["add", added]);
          if (new Set([...labels, ...added]).size > 100) {
            throw githubError("Validation Failed: Issues cannot have more than 100 labels", 422);
          }
          for (const name of added) labels.add(name);
        },
      },
    },
  };
  return {
    labels,
    calls,
    run(issueNumber = 1) {
      return applySizeLabel({
        github,
        core: { warning(message) { warnings.push(message); } },
        owner: "arcforgelabs",
        repo: "platform",
        issueNumber,
        files,
        labelNames: labels,
      });
    },
    warnings,
  };
}

test("selects the upstream size bands", async () => {
  const files = [{ filename: "tofu/github/main.tf", additions: 0, deletions: 0 }];
  const expected = [
    [0, "size: XS"],
    [49, "size: XS"],
    [50, "size: S"],
    [199, "size: S"],
    [200, "size: M"],
    [499, "size: M"],
    [500, "size: L"],
    [999, "size: L"],
    [1000, "size: XL"],
  ];
  for (const [lines, size] of expected) {
    files[0] = { filename: "tofu/github/main.tf", additions: lines, deletions: 0 };
    const state = fixture([], files);
    await state.run();
    assert.deepEqual([...state.labels], [size]);
  }
});

test("excludes docs and lockfiles and replaces a stale size first", async () => {
  const state = fixture(["size: XS", "area: docs"], [
    { filename: "tofu/github/main.tf", additions: 20, deletions: 20 },
    { filename: "docs/github-alignment/README.md", additions: 1000, deletions: 1000 },
    { filename: "pnpm-lock.yaml", additions: 1000, deletions: 0 },
    { filename: "yarn.lock", additions: 0, deletions: 1000 },
    { filename: "bun.lockb", additions: 1000, deletions: 1000 },
  ]);
  await state.run();
  assert.deepEqual(state.calls, []);
  assert.equal(state.labels.has("size: XS"), true);
  assert.equal(state.labels.has("area: docs"), true);
});

test("removes a stale size before adding the target size", async () => {
  const state = fixture(["size: XS"], [
    { filename: "tofu/github/main.tf", additions: 60, deletions: 0 },
  ]);
  await state.run();
  assert.deepEqual(state.calls[0], ["remove", "size: XS"]);
  assert.deepEqual(state.calls[1], ["add", ["size: S"]]);
  assert.equal(state.labels.has("size: S"), true);
});

test("warns and keeps a full label set when the cap blocks a new size", async () => {
  const occupied = Array.from({ length: 100 }, (_, index) => `area: ${index}`);
  const state = fixture(occupied, [{ filename: "tofu/github/main.tf", additions: 60, deletions: 0 }]);
  await state.run(250);
  assert.equal(state.labels.size, 100);
  assert.equal([...state.labels].some((name) => sizeLabels.includes(name)), false);
  assert.match(state.warnings[0], /size: S.*#250.*100 labels/);
});

test("propagates label errors other than the cap", async () => {
  const error = githubError("Resource not accessible by integration", 403);
  await assert.rejects(
    addLabelsWithinCap({
      github: { rest: { issues: { addLabels: async () => { throw error; } } } },
      core: { warning() {} },
      owner: "arcforgelabs",
      repo: "platform",
      issueNumber: 1,
      labels: ["maintainer"],
    }),
    error,
  );
});

