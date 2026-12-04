import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, existsSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { test } from 'node:test';
import captured from '../../test/fixtures/watch-pr-ci-queued-placeholder.mts';

const backend = String.raw`
const fs = require('node:fs');
const args = process.argv.slice(2);
if (args.shift() !== 'gh') throw Error('wrong transport');
fs.appendFileSync(process.env.CALLS, JSON.stringify(args) + '\n');
const fixture = JSON.parse(fs.readFileSync(process.env.FIXTURE, 'utf8'));
const runPath = 'repos/openclaw/openclaw/actions/runs/' + fixture.run.id;
const endpoint = args.find(arg => arg.startsWith('repos/'));
let value;
if (args[0] === 'browse') {
  console.log('https://github.com/openclaw/openclaw'); process.exit(0);
} else if (endpoint === 'repos/openclaw/openclaw/pulls/42') {
  const pr = fixture.graphql.data.repository.pullRequest;
  value = { state: 'open', merged_at: null, mergeable: null, head: { sha: pr.headRefOid } };
} else if (args[0] === 'run' && args[1] === 'view') {
  value = fixture.run;
} else if (args[0] === 'api' && args[1] === 'graphql') {
  value = fixture.graphql;
  if (args.some(arg => arg.includes('checkRunCountsByState'))) {
    value.data.repository.pullRequest.statusCheckRollup.contexts = {};
  }
} else if (endpoint?.startsWith('repos/openclaw/openclaw/actions/runs?head_sha=')) {
  value = { total_count: 1, workflow_runs: [{ ...fixture.run, event: 'pull_request' }] };
} else if (endpoint === 'repos/openclaw/openclaw/actions/workflows/ci.yml/runs') {
  value = { workflow_runs: [fixture.run] };
} else if (endpoint === runPath) {
  value = fixture.run;
} else if (endpoint?.startsWith(runPath + '/attempts/3/jobs?')) {
  value = fixture.jobs;
} else if (endpoint?.startsWith('repos/openclaw/openclaw/actions/jobs/')) {
  value = fixture.directJobs.find(job => job.id === Number(endpoint.split('/').at(-1)));
} else {
  throw Error('unexpected fixture request ' + JSON.stringify(args));
}
if (!value) throw Error('missing fixture response');
if (args.includes('--include')) process.stdout.write('HTTP/2 200 OK\r\n\r\n');
console.log(JSON.stringify(value));
`;

function replay(t, mutate = () => {}) {
  const root = mkdtempSync(join(tmpdir(), 'platform-queued-ci-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const fixture = structuredClone(captured);
  fixture.graphql.data.repository.pullRequest.state = 'OPEN';
  for (const job of [...fixture.jobs.jobs, ...fixture.directJobs]) {
    if (job.status === 'queued') job.runner_id = 0;
  }
  mutate(fixture);
  const fixturePath = join(root, 'fixture.json');
  writeFileSync(fixturePath, JSON.stringify(fixture));
  writeFileSync(join(root, 'octopool'), '#!' + process.execPath + '\n' + backend, { mode: 0o700 });
  const callsPath = join(root, 'calls.jsonl');
  const result = spawnSync(process.execPath, [resolve('scripts/watch-pr-ci.mjs'), '42',
    fixture.run.head_sha, '--repo', 'openclaw/openclaw', '--once', '--attach-timeout', '30', '--timeout', '30'], {
      encoding: 'utf8', timeout: 40000,
      env: { PATH: root + ':' + process.env.PATH, HOME: root,
        FIXTURE: fixturePath, CALLS: callsPath },
    });
  assert.ok(existsSync(callsPath), result.stdout + result.stderr);
  const calls = readFileSync(callsPath, 'utf8').trim().split('\n').map(JSON.parse);
  return { ...result, calls };
}

test('the real watcher reconciles zero-runner queued aliases with full direct proof', (t) => {
  const result = replay(t);
  assert.equal(result.status, 0, result.stdout + result.stderr);
  assert.match(result.stdout, /GREEN/);
  assert.equal(result.calls.filter(args => args.some(arg => arg.startsWith('repos/openclaw/openclaw/actions/jobs/'))).length, 14);
});

for (const [label, mutate] of [
  ['an assigned direct alias', fixture => { fixture.directJobs[0].runner_id = 7; }],
  ['a direct alias from another attempt', fixture => { fixture.directJobs[0].run_attempt = 4; }],
  ['a replacement without an assigned runner', fixture => {
    fixture.jobs.jobs.find(job => job.id === 98802098754).runner_id = 0;
  }],
]) test('zero-runner compatibility does not admit ' + label, (t) => {
  const result = replay(t, mutate);
  assert.notEqual(result.status, 0, result.stdout + result.stderr);
  assert.doesNotMatch(result.stdout, /GREEN/);
});

test('REST quota fallback collects same-name checks from each suite', (t) => {
  const root = mkdtempSync(join(tmpdir(), 'platform-rest-rollup-'));
  t.after(() => rmSync(root, {recursive: true, force: true}));
  const sha = 'b'.repeat(40);
  const backend = String.raw`
const a=process.argv.slice(2);a.shift();
if(a.includes("graphql")){console.error("GraphQL: API rate limit exceeded");process.exit(1);}
const endpoint=a.find(x=>x.startsWith("repos/"));
const sha="b".repeat(40);
let value;
if(endpoint.includes("/check-suites?")&&!endpoint.includes("/check-runs"))value={total_count:2,check_suites:[1,2].map(id=>({id,head_sha:sha,status:"completed",conclusion:"success",latest_check_runs_count:1}))};
else if(endpoint.includes("check-suites/")){const id=Number(endpoint.match(/check-suites\/(\d+)/)[1]);value={total_count:1,check_runs:[{id:10+id,head_sha:sha,name:"test",status:"completed",conclusion:"success",check_suite:{id}}]};}
else if(endpoint.includes("/status?"))value={total_count:1,sha,state:"success",statuses:[{id:30,context:"platform/ci-gate",state:"success"}]};
else if(endpoint.includes("actions/runs?"))value={total_count:2,workflow_runs:[1,2].map(id=>({id,check_suite_id:id,workflow_id:9,event:"pull_request",head_sha:sha}))};
else throw Error("Unexpected "+endpoint);
console.log(JSON.stringify(value));
`;
  writeFileSync(join(root, 'octopool'), '#!' + process.execPath + '\n' + backend, {mode: 0o700});
  const module = resolve('scripts/lib/watch-pr-ci-rollup.mts');
  const source = 'import {createPrRollupReader} from '+JSON.stringify(module)+';'+
    'const read=createPrRollupReader(7,"arcforgelabs/platform",()=>({state:"OPEN",headRefOid:"'+sha+'"}),()=>({timeout:10000}));'+
    'const result=read(Date.now()+10000);if(result.page.statusCheckRollup.contexts.totalCount!==3)throw Error("missing suites");';
  const result = spawnSync(process.execPath, ['--input-type=module', '-e', source], {
    encoding:'utf8',timeout:15000,env:{PATH:root+':'+process.env.PATH,HOME:root},
  });
  assert.equal(result.status,0,result.stdout+result.stderr);
  assert.match(result.stdout,/using REST/);
});
