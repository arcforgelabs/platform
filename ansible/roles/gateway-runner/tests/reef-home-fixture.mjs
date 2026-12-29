import {mkdtempSync} from 'node:fs';
import {resolve} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {tmpdir} from 'node:os';

// Run with node tests/reef-home-fixture.mjs /path/to/openclaw-2026.12.23
// Only generated data in a fresh temporary directory. No gateway connection.
const pkg=resolve(process.argv[2]);
assert.equal(JSON.parse(readFileSync(resolve(pkg,'package.json'),'utf8')).version,'2026.12.23');
const file=readFileSync(new URL('../files/platform-customer-gateway',import.meta.url),'utf8');
const program=file.split('REEF_HOME_JS = r"""')[1].split('import { readFileSync }')[0];
const {requireHomeSandbox}=await import('data:text/javascript;base64,'+Buffer.from(program).toString('base64'));
const h=mkdtempSync(resolve(tmpdir(),'reef-home-fixture-'));
const state=resolve(h,'.openclaw');
for(const key of Object.keys(process.env)) if(key.startsWith('OPENCLAW_')) delete process.env[key];
Object.assign(process.env,{HOME:h,USERPROFILE:h,OPENCLAW_HOME:h,OPENCLAW_STATE_DIR:state});
const sdk=await import(pathToFileURL(resolve(pkg,'dist/plugin-sdk/session-store-runtime.js')));
const agentId='reef',sessionKey='agent:reef:main',storePath=sdk.resolveStorePath(undefined,{agentId});
assert.equal(storePath,resolve(state,'agents/reef/sessions/sessions.json'));
const args={agentId,sessionKey,storePath};
const entry={sessionId:crypto.randomUUID(),updatedAt:Date.now(),label:'Original',lifecycleRevision:crypto.randomUUID(),createdSurface:'webchat',createdActor:{type:'human',source:'profile',id:'fixture'},createdVia:'dashboard',createdAt:Date.now(),permissionMode:'guarded'};
const ok=()=>true;
await sdk.upsertSessionEntry({...args,entry});
const original=await sdk.getSessionEntryAsync(args);
const {s:authorizeSessionAgentRun}=await import(pathToFileURL(resolve(pkg,'dist/session-sharing-policy-LQYHUBaf.mjs')));
const policy={sandbox:'required',agents:['reef'],sessions:{others:'view'}};
const admitted=(entry,p=policy)=>authorizeSessionAgentRun(
  {cfg:{},client:null,target:{agentId,canonicalKey:sessionKey,entry}}, {policy:p});
assert.match(admitted(original).message,/requires a sandboxed session/);
const other={...args,sessionKey:'agent:reef:untouched'};
await sdk.upsertSessionEntry({...other,entry:{sessionId:crypto.randomUUID(),updatedAt:Date.now(),label:'Separate'}});
const prior=await sdk.getSessionEntryAsync(other);
await assert.rejects(requireHomeSandbox(sdk,state,ok),/history/);
const db=new DatabaseSync(resolve(state,'agents/reef/agent/openclaw-agent.sqlite'));
const insert=db.prepare('INSERT INTO transcript_events (session_id,seq,event_json,created_at,navigation_valid) VALUES(?,?,?,?,0)');
for(let i=1;i<4;i++)insert.run(entry.sessionId,i,JSON.stringify({type:'message',id:'fixture-'+i}),Date.now());
const messages=()=>db.prepare('SELECT * FROM transcript_events ORDER BY seq').all();
const history=messages();
// Deliberately exercise conflict handling on this disposable synthetic store only.
const put=db.prepare('UPDATE session_nodes SET entry_json = ? WHERE session_key = ?');
for (const [extra, label] of [
  [{execHost:'gateway'},/conflict/], [{permissionMode:'full'},/conflict/],
  [{sandboxMode:'off'},/conflict/], [{activeWriterRunId:'working'},/conflict/],
  [{pendingShellCalls:[{}]},/conflict/], [{publicShare:{id:'x'}},/projection/]
]) {
  const raw=JSON.stringify({...original,...extra});
  put.run(raw,sessionKey);
  await assert.rejects(requireHomeSandbox(sdk,state,ok),label);
  assert.equal(db.prepare('SELECT entry_json FROM session_nodes WHERE session_key=?').get(sessionKey).entry_json,raw);
}
put.run(JSON.stringify(original),sessionKey);
let eligible=0;
await assert.rejects(requireHomeSandbox(sdk,state,()=>++eligible===1),/changed/);
await assert.rejects(requireHomeSandbox(sdk,state,()=>false),/changed/);
assert.deepEqual(await sdk.getSessionEntryAsync(args),original);
assert.equal(await requireHomeSandbox(sdk,state,ok),'required');
assert.deepEqual(await sdk.getSessionEntryAsync(args),{...original,sandbox:'required'});
assert.equal(await requireHomeSandbox(sdk,state,ok),'already-required');
const fixed=await sdk.getSessionEntryAsync(args);
assert.equal(admitted(fixed),null);
assert.ok(admitted(fixed,{...policy,agents:['other']}));
assert.deepEqual(messages(),history);
assert.deepEqual(await sdk.getSessionEntryAsync(other),prior);
db.close();
console.log('PASS: history, identity, actor, guarded mode, sibling session, stale gate, idempotence');
