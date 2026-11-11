// Platform reads its main baseline from push runs on main (see the header of
// ci-known-main-red.mjs). Run: node --test scripts/ci-known-main-red.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { createMainFailureClassifier } from "./ci-known-main-red.mjs";

const repository = "arcforgelabs/platform";
const sha = "a".repeat(40);

function mainRun(event) {
  return {
    id: 7,
    run_number: 70,
    run_attempt: 1,
    event,
    path: ".github/workflows/ci.yml",
    head_branch: "main",
    head_sha: sha,
    status: "completed",
    conclusion: "failure",
    repository: { full_name: repository },
    head_repository: { full_name: repository },
  };
}

function fakeApi(run, mainConclusion) {
  const routes = [];
  const api = async (route) => {
    routes.push(route);
    if (route.startsWith("/actions/workflows/ci.yml/runs?")) {
      return { workflow_runs: [run] };
    }
    if (route.startsWith("/actions/runs/7/attempts/1/jobs")) {
      return {
        total_count: 1,
        jobs: [
          {
            id: 70,
            run_id: 7,
            run_attempt: 1,
            name: "checks-roles",
            status: "completed",
            conclusion: mainConclusion,
          },
        ],
      };
    }
    throw new Error(`unexpected route ${route}`);
  };
  return { api, routes };
}

const prJob = { id: 9, name: "checks-roles", status: "completed", conclusion: "failure" };

test("a job that also fails on the newest main push run is pre-existing", async () => {
  const { api, routes } = fakeApi(mainRun("push"), "failure");
  const result = await createMainFailureClassifier({ repository, api }).classifyJob(prJob);
  assert.equal(result.class, "pre-existing");
  assert.equal(result.mainRunId, 7);
  assert.match(result.reason, /Job name only/u);
  assert.match(routes[0], /[?&]event=push&branch=main&/u);
});

test("a job that passes on the newest main push run is new", async () => {
  const { api } = fakeApi(mainRun("push"), "success");
  const result = await createMainFailureClassifier({ repository, api }).classifyJob(prJob);
  assert.equal(result.class, "new");
});

test("a main inventory with a non-push run is not trusted", async () => {
  const { api } = fakeApi(mainRun("schedule"), "failure");
  const result = await createMainFailureClassifier({ repository, api }).classifyJob(prJob);
  assert.equal(result.class, "unknown");
  assert.equal(result.reason, "Main CI evidence unavailable");
});
