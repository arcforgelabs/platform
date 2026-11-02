// Offline schema and stock policy check. No Gateway, config, credential or session access.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=process.argv[2];
if(!root) throw new Error('Usage: node check-policy.mjs <installed-openclaw-root>');
const version=JSON.parse(fs.readFileSync(path.join(root,'package.json'))).version;
assert.equal(version,'2026.10.9','Re-audit stock exports before another release');
const dist=path.join(root,'dist');
async function load(prefix,marker){
 const found=fs.readdirSync(dist).filter(n=>n.startsWith(prefix)&&n.endsWith('.mjs')).find(n=>fs.readFileSync(path.join(dist,n),'utf8').includes(marker));
 if(!found) throw new Error('Stock module not found: '+prefix);
 return import(pathToFileURL(path.join(dist,found)));
}
const {n:AgentEntrySchema}=await load('zod-schema.agent-runtime-','AgentEntrySchema as n');
const {t:OpenClawSchema}=await load('zod-schema-','OpenClawSchema as t');
const {i:resolvePolicies,t:buildSteps}=await load('conversation-tool-policy-pipeline-','resolveConversationToolPolicies as i');
const {t:apply}=await load('tool-policy-pipeline-','applyToolPolicyPipeline as t');
const {c:toolSearchConfig,b:dispatchers}=await load('tool-search-','TOOL_SEARCH_CONTROL_TOOL_NAMES as b');
const patch=JSON.parse(fs.readFileSync(new URL('./config.patch.json',import.meta.url)));
const entry=patch.agents.entries.cato;
AgentEntrySchema.parse({id:'cato',...entry});
const testConfig={agents:{entries:{cato:entry}},tools:{toolSearch:{enabled:true}}};
OpenClawSchema.parse(testConfig);
assert.equal(toolSearchConfig(testConfig).enabled,true);
assert.deepEqual([...dispatchers].sort(),['tool_call','tool_describe','tool_search']);
const names=['sessions_send','ask_user','read','write','edit','apply_patch','ls','exec','process','code_execution','browser','computer','nodes','terminal','web_search','web_fetch','image_generate','automations','plugins','openclaw','gateway','workboard_sessions_board_read','sessions','sessions_list','sessions_history','sessions_search','sessions_spawn','subagents','memory_search','memory_get','tool_search','tool_describe','tool_call','skill_workshop','transcripts','future_work_tool','message','heartbeat_respond'];
function offered(policy,grants=[]){
 const capabilityProfile={policy:{agentId:'cato',profile:'full',agentPolicy:policy}};
 const policies=resolvePolicies({capabilityProfile,additionalPolicyAllow:grants});
 return apply({tools:names.map(name=>({name})),toolMeta:()=>undefined,warn:()=>{},steps:buildSteps({capabilityProfile,policies})}).map(t=>t.name).sort();
}
const two=['ask_user','sessions_send'];
assert.deepEqual(offered(entry.tools),two);
assert.deepEqual(offered(entry.tools,dispatchers),two);
const allowOnly={allow:entry.tools.allow};
assert.deepEqual(offered(allowOnly,dispatchers),[...two,...dispatchers].sort(),'Negative control must reproduce F1 dispatcher leak');
assert.deepEqual(offered(entry.tools,['message']),[...two,'message'].sort(),'T3 decision remains necessary');
assert.deepEqual(offered({...entry.tools,deny:[...entry.tools.deny,'message']},['message']),two);
assert.deepEqual(offered(entry.tools,['heartbeat_respond']),two,'Automation group must deny heartbeat response');
console.log(JSON.stringify({version,level:'isolated stock schema and canonical policy pipeline; not actual model-offered inventory',schema:'PASS synthetic test config only',T2:'PASS testConfig toolSearch enabled, three runtime grants denied',negativeControl:'PASS allow-only leaks all three dispatchers',baseline:'PASS two tools',T3:'UNTESTED dock; synthetic message runtime grant survives until explicitly denied',heartbeat:'OFF in candidate; T4 N/A only after live confirmation',testedTools:names.length},null,2));
