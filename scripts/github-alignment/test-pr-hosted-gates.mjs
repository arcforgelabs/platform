import assert from 'node:assert/strict';
import { test } from 'node:test';
import { collectHostedGateEvidence, loadPreparedCiRuns, SCHEDULED_HOSTED_WORKFLOWS, runBelongsToPullRequest } from '../verify-pr-hosted-gates.mts';

const sha = 'b'.repeat(40);
const nowMs = Date.parse('2026-12-04T06:00:00Z');
function run(overrides = {}) {
  return { id: 42, run_number: 42, run_attempt: 1, name: 'CI', event: 'pull_request',
    status: 'completed', conclusion: 'success', head_sha: sha, head_branch: 'fixture',
    head_repository: { full_name: 'arcforgelabs/platform' }, pull_requests: [{ number: 7 }],
    path: '.github/workflows/ci.yml', created_at: '2026-12-04T05:50:00Z',
    updated_at: '2026-12-04T05:55:00Z', html_url: 'https://github.com/arcforgelabs/platform/actions/runs/42',
    ...overrides };
}
const collect = (runs, more = {}) => collectHostedGateEvidence({ sha, mainSha: 'a'.repeat(40),
  pr: 7, workflowRuns: runs, nowMs, ...more });

test('Platform requires its CI workflow, not absent upstream scheduled Testboxes', () => {
  assert.deepEqual(SCHEDULED_HOSTED_WORKFLOWS, []);
  const evidence = collect([run()]);
  assert.equal(evidence.headSha, sha);
  assert.ok(evidence.workflows.some((item) => item.id === 42));
});

for (const [label, overrides] of [
  ['failed CI', { conclusion: 'failure' }],
  ['pending CI', { status: 'in_progress', conclusion: null }],
  ['wrong head', { head_sha: 'c'.repeat(40) }],
  ['stale CI', { updated_at: '2026-12-01T05:55:00Z' }],
]) test('hosted evidence rejects ' + label, () => assert.throws(() => collect([run(overrides)])));

test('a later failed CI run cannot hide behind an older success', () => {
  assert.throws(() => collect([run(), run({ id: 43, run_number: 43, conclusion: 'failure',
    updated_at: '2026-12-04T05:59:00Z' })]));
});

const prepared = {
  repo: 'arcforgelabs/platform', sha, pr: 7, runId: 42,
  headBranch: 'fixture', headRepository: 'arcforgelabs/platform',
};
const readRunPage = (workflow_runs, total_count = workflow_runs.length) =>
  JSON.stringify({ workflow_runs, total_count });

test('merge rechecks the prepared ID in one exact-head CI query', () => {
  const requests = [];
  const runs = loadPreparedCiRuns(prepared, (endpoint) => {
    requests.push(endpoint);
    return readRunPage([run({ pull_requests: [] })]);
  }, nowMs);
  assert.deepEqual(requests, [
    `repos/arcforgelabs/platform/actions/workflows/ci.yml/runs?head_sha=${sha}&per_page=30&page=1`,
  ]);
  assert.equal(collect(runs, {
    pullRequestCommitShas: [sha],
    pullRequestHeadBranch: prepared.headBranch,
    pullRequestHeadRepository: prepared.headRepository,
  }).workflows[0].id, 42);
});

test('merge returns to full discovery if the prepared run no longer proves the exact head', () => {
  const cases = [
    readRunPage([run(), run({ id: 43, run_number: 43, conclusion: 'failure' })]),
    readRunPage([run({ run_attempt: 2, status: 'in_progress', conclusion: null })]),
    readRunPage([run({ pull_requests: [{ number: 8 }] })]),
    readRunPage([run({ head_sha: 'c'.repeat(40) })]),
    readRunPage([run({ updated_at: '2026-12-01T05:55:00Z' })]),
    readRunPage([run()], 2),
  ];
  for (const page of cases) {
    assert.equal(loadPreparedCiRuns(prepared, () => page, nowMs), undefined, page);
  }
});

test('a successful gate belongs to this workflow attempt, not an earlier rerun', () => {
  const running = run({ run_attempt: 2, status: 'in_progress', conclusion: null });
  const job = { name: 'platform/ci-gate', run_id: 42, run_attempt: 1, status: 'completed',
    conclusion: 'success', completed_at: '2026-12-04T05:55:00Z' };
  assert.throws(() => collect([running], { ciGateJobs: [job] }));
  const evidence = collect([running], { ciGateJobs: [{ ...job, run_attempt: 2 }] });
  assert.equal(evidence.headSha, sha);
});

test('PR cohort selection rejects an explicitly different PR', () => {
  assert.equal(runBelongsToPullRequest(run({ pull_requests: [{ number: 8 }] }), 7, new Set([sha]), 'fixture', 'arcforgelabs/platform'), false);
});


test('a patch-identical run cannot replace failed or missing exact-head CI', () => {
  const prior = run({ head_sha: 'c'.repeat(40), id: 41, run_number: 41 });
  const execGit = (args) => args[0] === 'diff' ? 'same patch' : 'd'.repeat(40) + (args[0] === 'patch-id' ? ' ' + '0'.repeat(40) : '');
  for (const current of [[], [run({ conclusion: 'failure' })]]) {
    let reuseRead = false;
    assert.throws(() => collect(current, { execGit,
      loadCiReuseCandidates: () => { reuseRead = true; return [prior]; },
    }));
    assert.equal(reuseRead, false);
  }
});

test('changed paths retain Unicode, whitespace, newlines and literal quotes', async () => {
  const { loadPullRequestChangedPaths } = await import('../verify-pr-hosted-gates.mts');
  const names = ['src/café.ts', 'src/tab\t.ts', 'src/line\n.ts', ' trailing.ts ', '"quoted".ts'];
  let call;
  assert.deepEqual(loadPullRequestChangedPaths('a', 'b', (args) => {
    call = args; return names.join('\0') + '\0';
  }), names);
  assert.deepEqual(call, ['diff', '--name-only', '-z', 'a...b']);
});


test('real Git supplies literal changed paths without quotePath loss', async (t) => {
  const {mkdtempSync, writeFileSync, rmSync} = await import('node:fs');
  const {tmpdir} = await import('node:os');
  const {join} = await import('node:path');
  const {execFileSync} = await import('node:child_process');
  const {loadPullRequestChangedPaths} = await import('../verify-pr-hosted-gates.mts');
  const root = mkdtempSync(join(tmpdir(), 'platform-path-proof-'));
  t.after(() => rmSync(root, {recursive: true, force: true}));
  const git = (...args) => execFileSync('git', ['-C', root, ...args], {encoding: 'utf8', env: {
    PATH: process.env.PATH, HOME: root, GIT_CONFIG_NOSYSTEM: '1',
    GIT_AUTHOR_NAME: 'Fixture', GIT_AUTHOR_EMAIL: 'fixture@example.invalid',
    GIT_COMMITTER_NAME: 'Fixture', GIT_COMMITTER_EMAIL: 'fixture@example.invalid',
  }});
  git('init', '-q'); git('commit', '--allow-empty', '-qm', 'base');
  const base = git('rev-parse', 'HEAD').trim();
  const names = ['café.ts', 'tab\t.ts', 'line\n.ts', ' leading.ts', '"quote".ts'];
  for (const name of names) writeFileSync(join(root, name), 'fixture\n');
  git('add', '.'); git('commit', '-qm', 'paths');
  const head = git('rev-parse', 'HEAD').trim();
  assert.deepEqual(loadPullRequestChangedPaths(base, head, (args) => git(...args)).sort(), names.sort());
});

test('a same-name workflow cannot replace the actual CI workflow', () => {
  const other = run({path: '.github/workflows/other.yml', id: 999, run_number: 999});
  assert.throws(() => collect([other]));
  assert.throws(() => collect([run({conclusion: 'failure'}), other]));
  assert.throws(() => collect([run({path: undefined})]));
  assert.equal(collect([run(), other]).headSha, sha);
});

test('admin admission refuses unresolved, missing, and truncated review threads', async () => {
  const {requireResolvedAdminThreads} = await import('../pr-lib/merge-prior-ci.mjs');
  const threads = (nodes, hasNextPage=false) => ({reviewDecision:'APPROVED', reviewThreads:{nodes,pageInfo:{hasNextPage}}});
  assert.doesNotThrow(() => requireResolvedAdminThreads(threads([{isResolved:true}])));
  assert.doesNotThrow(() => requireResolvedAdminThreads(threads([])));
  assert.throws(() => requireResolvedAdminThreads(threads([{isResolved:false}])));
  assert.throws(() => requireResolvedAdminThreads(threads([],true)));
  assert.throws(() => requireResolvedAdminThreads({reviewDecision:'APPROVED'}));
});

test('exact-head CI belongs to the selected PR, including discovered runs', () => {
  const other = run({pull_requests:[{number:8}]});
  assert.throws(() => collect([other]));
  assert.throws(() => collect([], {loadExactHeadEvidence:()=>({workflowRuns:[other],ciGateJobs:[]})}));
  const fork = run({pull_requests:[]});
  assert.throws(() => collect([fork]));
  assert.equal(collect([fork], {pullRequestCommitShas:[sha],pullRequestHeadBranch:'fixture',
    pullRequestHeadRepository:'arcforgelabs/platform'}).headSha, sha);
  assert.throws(() => collect([fork], {pullRequestCommitShas:[sha],pullRequestHeadBranch:'wrong',
    pullRequestHeadRepository:'arcforgelabs/platform'}));
});
