import assert from "node:assert/strict";

// Only the restricted workstation controller on protected main calls this.
// No caller-selected name, repository, workflow, runner or update operation.
export async function createSecurityGroup(api) {
  const name = "platform-security-trusted";
  const workflow = "arcforgelabs/platform/.github/workflows/ci-security-canary.yml@refs/heads/main";
  const all = await api("/runner-groups?per_page=100");
  assert(all.total_count === all.runner_groups.length);
  assert(!all.runner_groups.some(g => g.name.toLowerCase() === name));
  const result = await api("/runner-groups", "POST", {
    name, visibility: "selected", selected_repository_ids: [1409878220],
    allows_public_repositories: false, restricted_to_workflows: true,
    selected_workflows: [workflow],
  });
  const id = result.id;
  assert(Number.isSafeInteger(id) && id > 0 && !all.runner_groups.some(g => g.id === id));
  assert(id !== 16 && id !== 17);
  const path = "/runner-groups/" + id;
  const g = await api(path);
  assert(g.id === id && g.name === name && g.default === false && g.inherited === false);
  assert(g.visibility === "selected" && g.allows_public_repositories === false);
  assert(g.restricted_to_workflows === true);
  assert.deepEqual(g.selected_workflows, [workflow]);
  const repos = await api(path + "/repositories");
  assert(repos.total_count === 1 && repos.repositories.length === 1);
  assert(repos.repositories[0].id === 1409878220 && repos.repositories[0].private === true);
  const slots = await api(path + "/runners");
  assert(slots.total_count === 0 && slots.runners.length === 0);
  console.log("Verified empty security canary group", id);
}
