import assert from "node:assert/strict";
import test from "node:test";
import { createSecurityGroup } from "./security-group.mjs";

function fixture() {
  const body = {
    name: "platform-security-trusted", visibility: "selected", selected_repository_ids: [1409878220],
    allows_public_repositories: false, restricted_to_workflows: true,
    selected_workflows: ["arcforgelabs/platform/.github/workflows/ci-security-canary.yml@refs/heads/main"],
  };
  const groups = { total_count: 2, runner_groups: [{ id: 16, name: "ci" }, { id: 17, name: "pr" }] };
  const group = { ...body, id: 99, default: false, inherited: false };
  const repos = { total_count: 1, repositories: [{ id: 1409878220, private: true }] };
  const runners = { total_count: 0, runners: [] };
  const writes = [];
  async function api(path, method = "GET", data) {
    if (method !== "GET") {
      writes.push({ path, method, data });
      return group;
    }
    return new Map([
      ["/runner-groups?per_page=100", groups], ["/runner-groups/99", group],
      ["/runner-groups/99/repositories", repos], ["/runner-groups/99/runners", runners],
    ]).get(path);
  }
  return { body, groups, group, repos, runners, api, writes };
}

test("only the empty private canary group", async () => {
  const f = fixture();
  await createSecurityGroup(f.api);
  assert.deepEqual(f.writes, [{ path: "/runner-groups", method: "POST", data: f.body }]);
});

test("never reuse an existing group or guess from a partial list", async () => {
  for (const change of [f => f.groups.total_count++, f => f.groups.runner_groups[0].name = f.body.name]) {
    const f = fixture();
    change(f);
    await assert.rejects(createSecurityGroup(f.api));
    assert.equal(f.writes.length, 0);
  }
});

test("refuse broader or ambiguous readback without a second write", async () => {
  for (const change of [
    f => f.group.id = 17, f => f.group.inherited = true, f => f.group.restricted_to_workflows = false,
    f => f.group.selected_workflows = ["other"], f => f.group.visibility = "all",
    f => f.group.allows_public_repositories = true, f => f.repos.repositories[0].private = false,
    f => f.repos.total_count++, f => f.runners.total_count++,
  ]) {
    const f = fixture();
    change(f);
    await assert.rejects(createSecurityGroup(f.api));
    assert.equal(f.writes.length, 1);
  }
});
