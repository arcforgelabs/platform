import assert from 'node:assert/strict';
import { test } from 'node:test';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, mkdirSync, writeFileSync, readFileSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const transport = pathToFileURL(resolve('scripts/lib/plain-gh.mjs')).href;
function writeBackend(bin, name, source) {
  writeFileSync(join(bin, name), '#!' + process.execPath + '\n' + source, { mode: 0o755 });
}

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'platform-pr-transport-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const bin = join(root, 'bin');
  mkdirSync(bin);
  const log = join(root, 'calls.jsonl');
  const backend = 'const fs=require("node:fs"); fs.appendFileSync(process.env.CALLS,JSON.stringify({args:process.argv.slice(2),strict:process.env.OCTOPOOL_NO_FALLBACK,token:process.env.GH_TOKEN})+"\\n"); if(process.env.REFUSE)process.exit(77);console.log("fixture-result");\n';
  writeBackend(bin, 'octopool', backend);
  writeBackend(bin, 'gh', backend);
  const env = { PATH: bin + ':' + process.env.PATH, HOME: root, CALLS: log,
    OPENCLAW_GH_BIN: join(bin, 'writer-override'), OCTOPOOL_NO_FALLBACK: '1' };
  const run = (body, extra = {}) => spawnSync(process.execPath, ['--input-type=module', '-e',
    'import * as api from ' + JSON.stringify(transport) + ';\n' + body], {
    env: { ...env, ...extra }, encoding: 'utf8', timeout: 10000,
  });
  const calls = () => existsSync(log) ? readFileSync(log, 'utf8').trim().split('\n').map(JSON.parse) : [];
  return { root, bin, env, run, calls };
}

test('writer arguments and strict admission reach Octopool without raw CLI selection', (t) => {
  const f = fixture(t);
  const args = ['pr', 'merge', '42', '--squash', '--match-head-commit', 'b'.repeat(40),
    '--subject', 'Keep exact text', '--body-file', join(f.root, 'body.txt')];
  writeFileSync(args.at(-1), 'Exact body\n');
  const result = f.run('api.execPlainGh(' + JSON.stringify(args) + ', {encoding:"utf8"});');
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(f.calls(), [{ args: ['gh', ...args], strict: '1' }]);
});

test('private reads use native gh without Octopool or writer overrides', (t) => {
  const f = fixture(t);
  rmSync(join(f.bin, 'octopool'));
  const result = f.run('api.execGhRead(["api","repos/arcforgelabs/platform"], {encoding:"utf8"});');
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(f.calls(), [{ args: ['api', 'repos/arcforgelabs/platform'] }]);
});

test('async reads and writers preserve their distinct admitted routes', (t) => {
  const f = fixture(t);
  const result = f.run('await api.execGhReadAsync(["api","user"]); await api.execPlainGhAsync(["api","user"]);');
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(f.calls(), [{ args: ['api', 'user'] }, { args: ['gh', 'api', 'user'], strict: '1' }]);
});

test('private async and sync reads honor the shim’s native gh pin', (t) => {
  const f = fixture(t);
  const native = join(f.bin, 'native-gh');
  writeBackend(f.bin, 'native-gh', 'console.log("native");\n');
  writeBackend(f.bin, 'gh', 'throw Error("shim must not run");\n');
  const result = f.run(`
    console.log(api.execGhRead(["api", "user"], {encoding:"utf8"}).trim());
    console.log((await api.execGhReadAsync(["api", "user"])).trim());
  `, { OCTOPOOL_GH_PATH: native });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout, 'native\nnative\n');
});

test('the read CLI refuses mutation arguments before starting a child', (t) => {
  const f = fixture(t);
  for (const args of [['pr', 'edit', '42'], ['api', 'graphql', '-f', 'query=mutation{}'],
    ['api', 'users/fixture', '--method', 'POST']]) {
    const result = spawnSync(process.execPath, [resolve('scripts/pr-lib/github.mjs'), 'read', ...args],
      { env: f.env, encoding: 'utf8', timeout: 10000 });
    assert.equal(result.status, 1, result.stderr);
    assert.match(result.stderr, /Unsupported GitHub read command/);
  }
  assert.deepEqual(f.calls(), []);
});

test('the preflight reports caller auth and rewrite policy failures independently of reads', (t) => {
  const f = fixture(t);
  writeBackend(f.bin, 'gh', 'console.log("arcforgelabs/platform");\n');
  writeBackend(f.bin, 'octopool', String.raw`
const args = process.argv.slice(2);
if (args[0] === 'whoami') {
  console.log(JSON.stringify({ server: 'https://octopool.arcforge.au', pool: 'maintainers', login: 'fixture' }));
} else if (args[0] === 'health') {
  if (process.env.PREFLIGHT_FAILURE === 'auth') {
    console.error('401 Unauthorized: invalid_auth secret-fixture-detail');
    process.exit(1);
  }
} else if (JSON.stringify(args) === JSON.stringify(['gh', 'api', '--hostname', 'github.com', '--method', 'GET', 'user', '--include']) && process.env.OCTOPOOL_NO_FALLBACK === '1') {
  if (process.env.PREFLIGHT_FAILURE === 'policy') {
    console.error('string rewrite policy unavailable or invalid');
    process.exit(1);
  }
  console.log('HTTP/2 200 OK\r\n\r\n' + JSON.stringify({ login: 'fixture' }));
} else {
  throw Error('unexpected preflight call');
}
`);
  const run = (failure, ...args) => spawnSync(process.execPath,
    [resolve('scripts/github-alignment/preflight.mjs'), ...args], {
      env: { ...f.env, PATH: f.bin, PREFLIGHT_FAILURE: failure }, encoding: 'utf8', timeout: 10000,
    });
  assert.equal(run('').status, 0);
  for (const [failure, expected] of [['auth', /rejected its caller token/], ['policy', /rewrite policy/]]) {
    const result = run(failure);
    assert.equal(result.status, 1);
    assert.match(result.stdout, /read access verified/);
    assert.match(result.stderr, expected);
    assert.doesNotMatch(result.stderr, /secret-fixture-detail/);
  }
  rmSync(join(f.bin, 'octopool'));
  assert.match(run('').stderr, /Octopool is missing from PATH/);
  assert.equal(run('', '--read-only').status, 0);
});

test('writer refusal remains a single refusal with no raw CLI retry', (t) => {
  const f = fixture(t);
  const result = f.run('api.execPlainGh(["pr","merge","42"], {encoding:"utf8"});', { REFUSE: '1' });
  assert.notEqual(result.status, 0);
  assert.equal(f.calls().length, 1);
  assert.equal(f.calls()[0].strict, '1');
  assert.equal(f.calls()[0].args[0], 'gh');
});

test('shell writer uses the same strict Octopool route', (t) => {
  const f = fixture(t);
  const result = spawnSync('bash', ['-c', 'source "$1"; gh_plain api user', 'fixture',
    resolve('scripts/lib/plain-gh.sh')], { env: { PATH: join(f.root, 'bin') + ':' + process.env.PATH,
      HOME: f.root, CALLS: join(f.root, 'calls.jsonl') }, encoding: 'utf8', timeout: 10000 });
  assert.equal(result.status, 0, result.stderr);
  assert.deepEqual(f.calls(), [{ args: ['gh', 'api', 'user'], strict: '1' }]);
});


test('async request budgets count original REST arguments before the Octopool prefix', (t) => {
  const f = fixture(t);
  const result = f.run('await api.withGithubRequestBudget(2, async budget => { await api.execGhReadAsync(["api","user"]); await api.execPlainGhAsync(["api","user"]); if (budget.used !== 2) throw Error("wrong count"); try { await api.execGhReadAsync(["api","user"]); throw Error("budget allowed a third call"); } catch(error) { if (!error.message.includes("budget exhausted")) throw error; } });');
  assert.equal(result.status, 0, result.stderr);
  assert.equal(f.calls().length, 2);
  assert.deepEqual(f.calls().map((call) => call.strict), [undefined, '1']);
});

test('async budgets refuse hidden pagination before any transport call', (t) => {
  const f = fixture(t);
  const result = f.run('await api.withGithubRequestBudget(2, () => api.execGhReadAsync(["api","user","--paginate"]));');
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /requires explicit REST requests/);
});

for (const context of ['platform/dependency-review', 'platform/security-sensitive-review']) {
  test('guard history records its first pending status for ' + context, async () => {
    const { readSecurityReviewHistory } = await import('../github/guard-shared.mjs');
    const statuses = [{context, description: 'PR #7: Review pending', creator: {login: 'github-actions[bot]', type: 'Bot'}}];
    const history = await readSecurityReviewHistory({paginate: async () => statuses}, 'arcforgelabs', 'platform', 'b'.repeat(40));
    assert.deepEqual(history.pullRequestNumbers, [7]);
    assert.equal(history.counts.get(context), 1);
  });
}

test('a passing required check does not require unrelated suite jobs to pass', (t) => {
  const root = mkdtempSync(join(tmpdir(), 'platform-required-suite-'));
  t.after(() => rmSync(root, {recursive:true,force:true}));
  const backend = `
const args=process.argv.slice(2);if(args[0]!=="api")throw Error("route");
if(process.env.OCTOPOOL_NO_FALLBACK)throw Error("private check facts require admitted reads");
const endpoint=args.find(a=>a.startsWith("repos/"));const sha="b".repeat(40);
const check={id:5,name:"required",head_sha:sha,app:{id:99},status:"completed",conclusion:"success",check_suite:{id:7}};
let value;
if(endpoint.includes("check-runs?"))value=[{total_count:1,check_runs:[check]}];
else if(endpoint.includes("/status?"))value=[{total_count:0,sha,state:"pending",statuses:[]}];
else if(endpoint.includes("check-suites?"))value=[{total_count:1,check_suites:[{id:7,head_sha:sha,app:{id:99},status:"completed",conclusion:"failure",latest_check_runs_count:2}]}];
else throw Error(endpoint);
console.log(JSON.stringify(value));
`;
  writeBackend(root, 'gh', backend);
  const module = pathToFileURL(resolve('scripts/pr-lib/merge-rest.mjs')).href;
  const source = 'import {readRequiredMergeChecksAsync} from '+JSON.stringify(module)+';'+
    'const rows=await readRequiredMergeChecksAsync({host:"github.com",nameWithOwner:"arcforgelabs/platform"},"b".repeat(40),'+
    '{rules:[{type:"required_status_checks",parameters:{required_status_checks:[{context:"required",integration_id:99}]}}]});'+
    'if(rows.length!==1||rows[0].state!=="SUCCESS")throw Error(JSON.stringify(rows));';
  const result=spawnSync(process.execPath,['--input-type=module','-e',source],{
    encoding:'utf8',timeout:10000,env:{PATH:root+':'+process.env.PATH,HOME:root,OCTOPOOL_NO_FALLBACK:'1'},
  });
  assert.equal(result.status,0,result.stdout+result.stderr);
});

for (const route of ['read', 'plain']) {
  test('PR files preserve the selected ' + route + ' metadata route', (t) => {
    const f = fixture(t);
    writeBackend(f.bin, route === 'plain' ? 'octopool' : 'gh', `
const fs=require('node:fs');
const args=process.argv.slice(2);
if (${JSON.stringify(route)} === 'plain' && args.shift() !== 'gh') throw Error('wrong route');
fs.appendFileSync(process.env.CALLS,JSON.stringify({args,strict:process.env.OCTOPOOL_NO_FALLBACK})+'\\n');
const endpoint=args.find(a=>a.startsWith('repos/'));
if(endpoint?.includes('/files?'))console.log(JSON.stringify([[{filename:'literal file.txt',additions:1,deletions:0,status:'added'}]]));
else if(endpoint?.endsWith('/pulls/2039'))console.log(JSON.stringify({number:2039,head:{sha:'b'.repeat(40)}}));
else if(args[0]==='browse')console.log('https://github.com/arcforgelabs/platform');
else throw Error('unexpected request: '+JSON.stringify(args));
`);
    const result = spawnSync(process.execPath, [resolve('scripts/pr-lib/github.mjs'), route,
      'pr','view','2039','--repo','arcforgelabs/platform','--json','number,files'], {
      env:{PATH:join(f.root,'bin')+':'+process.env.PATH,HOME:f.root,CALLS:join(f.root,'calls.jsonl'),
        OCTOPOOL_NO_FALLBACK:'1'},encoding:'utf8',timeout:10000});
    assert.equal(result.status,0,result.stderr);
    assert.deepEqual(JSON.parse(result.stdout),{number:2039,files:[{path:'literal file.txt',additions:1,deletions:0,changeType:'ADDED'}]});
    const metadata=f.calls().filter(call=>call.args[0]==='api');
    assert.equal(metadata.length,2);
    assert.deepEqual(metadata.map(call=>call.strict),route==='plain'?['1','1']:[undefined,undefined]);
    assert.ok(metadata.every(call=>call.args.includes('Cache-Control: max-age=0')));
  });
}

test('shell review reads retain the PR locator and jq filter without Octopool', (t) => {
  const f = fixture(t);
  writeBackend(f.bin, 'octopool', 'throw Error("review read reached protected transport");\n');
  writeBackend(f.bin, 'gh', `
const args = process.argv.slice(2);
if (!args.includes('repos/arcforgelabs/platform/pulls/42') || !args.includes('github.com')) {
  throw Error('wrong PR locator');
}
console.log(JSON.stringify({ number: 42, title: 'Platform review' }));
`);
  const result = spawnSync('bash', ['-c',
    'source "$1"; pr_gh pr view 42 --repo github.com/arcforgelabs/platform --json number,title --jq ".title"',
    'fixture', resolve('scripts/pr-lib/github.sh')], { env: f.env, encoding: 'utf8', timeout: 10000 });
  assert.equal(result.status, 0, result.stderr);
  assert.equal(result.stdout.trim(), 'Platform review');
});

test('cleanup head uses the protected REST route and rejects a changed head', (t) => {
  const f = fixture(t);
  const sha = 'b'.repeat(40);
  const repo = { id: 'REPO', nameWithOwner: 'arcforgelabs/platform', url: 'https://github.com/arcforgelabs/platform' };
  const branch = 'fix/cleanup';
  const body = { number: 42, html_url: repo.url + '/pull/42', merged: true, head: {
    ref: branch, sha, repo: { full_name: repo.nameWithOwner, name: 'platform', owner: { login: 'arcforgelabs' } },
  } };
  writeBackend(f.bin, 'gh', 'throw Error("cleanup must use the protected transport");\n');
  writeBackend(f.bin, 'octopool', `
const args = process.argv.slice(2);
if (process.env.OCTOPOOL_NO_FALLBACK !== '1' || args[0] !== 'gh' || args[1] !== 'api' ||
    !args.includes('--include') || !args.includes('repos/arcforgelabs/platform/pulls/42') ||
    args.includes('--method')) throw Error('wrong protected read');
console.log('HTTP/2 200 OK\\r\\n\\r\\n' + ${JSON.stringify(JSON.stringify(body))});
`);
  const run = (head) => spawnSync(process.execPath,
    [resolve('scripts/pr-lib/merge-rest.mjs'), 'cleanup-head', JSON.stringify(repo), '42', head],
    { env: { ...f.env, OCTOPOOL_NO_FALLBACK: '' }, encoding: 'utf8', timeout: 10000 });
  const valid = run(sha);
  assert.equal(valid.status, 0, valid.stderr);
  assert.deepEqual(JSON.parse(valid.stdout), { branch, repository: repo.nameWithOwner });
  const changed = run('c'.repeat(40));
  assert.notEqual(changed.status, 0);
  assert.match(changed.stderr, /invalid merged PR head identity for cleanup/);
});

test('current workflow completion refuses a replacement comment with the same marker', () => {
  const result = spawnSync('bash', ['-c', `
source "$1"
PR_WORKFLOW_RECOVERY_ACTION=complete
merge_outcome_init() {
  MERGE_OUTCOME_OID=fixture
  MERGE_OUTCOME_RECORD='{"version":1,"phase":"commented","attempt":"e6f668b5-ae48-4bfd-bf24-830b40e60a4f"}'
  MERGE_REPO_URL=https://github.com/arcforgelabs/platform
}
merge_outcome_reconcile() { return 0; }
merge_outcome_require_cleanup_absent() { return 0; }
merge_rest() { printf '%s\n' "$MERGE_REPO_URL/pull/42#issuecomment-456"; }
merge_outcome_write() { echo 'unexpected receipt write'; return 99; }
merge_outcome_post_comment() { echo 'unexpected comment POST'; return 99; }
merge_complete 42 fixture 123
`, 'fixture', resolve('scripts/pr-lib/merge-outcome.sh')], { encoding: 'utf8', timeout: 10000 });
  assert.equal(result.status, 1);
  assert.match(result.stdout + result.stderr, /requires the original completion comment ID/);
  assert.doesNotMatch(result.stdout + result.stderr, /unexpected (receipt write|comment POST)/);
});

test('completion comment uses a protected GET for the exact ID and merge attempt', (t) => {
  const f = fixture(t);
  const repo = { id: 'REPO', nameWithOwner: 'arcforgelabs/platform', url: 'https://github.com/arcforgelabs/platform' };
  const attempt = 'e6f668b5-ae48-4bfd-bf24-830b40e60a4f';
  const url = repo.url + '/pull/42#issuecomment-123';
  writeBackend(f.bin, 'gh', 'throw Error("completion comment must use the protected transport");\n');
  writeBackend(f.bin, 'octopool', `
const args = process.argv.slice(2);
if (process.env.OCTOPOOL_NO_FALLBACK !== '1' || args[0] !== 'gh' || args[1] !== 'api' ||
    !args.includes('--include') || !args.includes('repos/arcforgelabs/platform/issues/comments/123') ||
    args.includes('--method')) throw Error('wrong protected comment read');
console.log('HTTP/2 200 OK\\r\\n\\r\\n' + JSON.stringify({id: 123, html_url: ${JSON.stringify(url)}, body: '<!-- openclaw-merge:${attempt} -->'}));
`);
  const run = (marker) => spawnSync(process.execPath,
    [resolve('scripts/pr-lib/merge-rest.mjs'), 'completion-comment', JSON.stringify(repo), '42', '123', marker],
    { env: { ...f.env, OCTOPOOL_NO_FALLBACK: '' }, encoding: 'utf8', timeout: 10000 });
  assert.equal(run(attempt).stdout.trim(), url);
  const mismatch = run('a2f668b5-ae48-4bfd-bf24-830b40e60a4f');
  assert.notEqual(mismatch.status, 0);
  assert.match(mismatch.stderr, /original completion comment ID or attempt marker does not match/);
});

for (const mode of ['checks', 'async-policy']) {
  test('merge ' + mode + ' keeps actor authority strict and fact reads private-capable', (t) => {
    const f = fixture(t);
    const backend = String.raw`
const fs=require('node:fs');const args=process.argv.slice(2);
const isProtected = args[0] === 'gh';
if (isProtected) args.shift();
const endpoint=args.find(a=>a.startsWith('repos/'));const raw=args.includes('--include');
fs.appendFileSync(process.env.CALLS,JSON.stringify({args,strict:process.env.OCTOPOOL_NO_FALLBACK})+'\n');
if(raw!==isProtected||(raw?'1':undefined)!==process.env.OCTOPOOL_NO_FALLBACK)throw Error('wrong read authority');
const authority={id:1,node_id:'REPO',full_name:'arcforgelabs/platform',html_url:'https://github.com/arcforgelabs/platform',permissions:{push:true}};
const sha='b'.repeat(40);let value;
if(endpoint==='repos/arcforgelabs/platform')value=authority;
else if(endpoint.endsWith('/git/ref/heads/main'))value={ref:'refs/heads/main',object:{type:'commit',sha:'a'.repeat(40)}};
else if(endpoint.includes('/rules/branches/main'))value=[[]];
else if(endpoint.endsWith('/pulls/2041'))value={number:2041,node_id:'PR',title:'Fixture',html_url:authority.html_url+'/pull/2041',base:{repo:authority,ref:'main',sha:'a'.repeat(40)},head:{sha,ref:'fixture'},state:'open',merged:false,draft:false,mergeable:true,mergeable_state:'clean',auto_merge:null};
else throw Error(endpoint);
console.log((raw?'HTTP/2 200 OK\r\n\r\n':'')+JSON.stringify(value));
`;
    writeBackend(f.bin, 'gh', backend);
    writeBackend(f.bin, 'octopool', backend);
    const module=pathToFileURL(resolve('scripts/pr-lib/merge-rest.mjs')).href;
    const repo={id:'REPO',nameWithOwner:'arcforgelabs/platform',url:'https://github.com/arcforgelabs/platform'};
    const source='import {readMergePolicyAsync} from '+JSON.stringify(module)+';await readMergePolicyAsync({host:"github.com",nameWithOwner:"arcforgelabs/platform"});';
    const result=spawnSync(process.execPath,mode==='checks'?[resolve('scripts/pr-lib/merge-rest.mjs'),'checks',JSON.stringify(repo),'2041']:['--input-type=module','-e',source],{env:{PATH:join(f.root,'bin')+':'+process.env.PATH,HOME:f.root,CALLS:join(f.root,'calls.jsonl'),OCTOPOOL_NO_FALLBACK:'1'},encoding:'utf8',timeout:10000});
    assert.equal(result.status,0,result.stdout+result.stderr);
    const calls=f.calls();assert.ok(calls.some(call=>!call.strict));
    for(const call of calls)assert.equal(call.strict,call.args.includes('--include')?'1':undefined);
    if(mode==='checks'){assert.deepEqual(JSON.parse(result.stdout),[]);assert.ok(calls.filter(call=>call.strict==='1').length>=2);}
  });
}
