import test from 'node:test'
import assert from 'node:assert/strict'
import plugin,{maintain} from '../files/agent-maintenance/index.mjs'

const parallel={source:'npm',version:'2026.12.20',resolvedName:'@openclaw/parallel-plugin',
 resolvedVersion:'2026.12.20',integrity:'sha512-Ekh7/pgU8C2pQ8Unp2CFhKkJy5qiSNTX08BGw7qXRH/6iYKxtGdNk2uRhFyIhTpJ0YYSqBsxDNzEUhX+xwuRTA=='}
function fixture(record,update={update:{}}) {
 const calls=[]
 const registry={state:'stale',current:{installRecords:record?{parallel:record}:{},plugins:record?[{pluginId:'parallel',enabled:false}]:[]}}
 const run=async args=>{
  calls.push(args)
  if(args[0]==='--version')return 'OpenClaw 2026.12.20 (test)'
  if(args[0]==='update')return update
  if(args[1]==='registry'){
   if(args.includes('--refresh'))registry.state='fresh'
   return registry
  }
  if(args[1]==='inspect')return {install:parallel,plugin:{id:'parallel',enabled:false,status:'disabled'}}
  assert.equal(args[2],'plugins.install')
  return {ok:true,plugin:{id:'parallel'}}
 }
 return {calls,run,registry,invoke:input=>maintain(input,run,async()=>{})}
}
const request={action:'install',plugin:'parallel'}
test('only fixed operations and IDs reach the host',async()=>{
 const f=fixture()
 for(const data of [{...request,plugin:'local_browser'},{...request,plugin:'arcforgelabs-robo-local-browser'},
  {...request,plugin:'__proto__'},{...request,path:'file.tgz'},{...request,plugin:'x; echo test'},{action:'exec'}, {action:'repair_registry',plugin:'parallel'}])
  await assert.rejects(f.invoke(data))
 assert.equal(f.calls.length,0)
})
test('install only the reviewed exact version',async()=>{
 const f=fixture()
 assert.equal((await f.invoke(request)).changed,true)
 const args=JSON.parse(f.calls.find(x=>x[2]==='plugins.install').at(-1))
 assert.deepEqual(args,{mode:'install',source:'npm',enable:false,expectedPluginId:'parallel',
   spec:'@openclaw/parallel-plugin@2026.12.20',expectedIntegrity:parallel.integrity,pin:true})
})
test('preserve disabled state without accepting new permissions on repair',async()=>{
 const f=fixture(parallel)
 assert.equal((await f.invoke(request)).changed,false)
 assert.equal((await f.invoke({...request,action:'repair'})).enabled,false)
 assert.ok(!JSON.stringify(f.calls).includes('acknowledgeCapabilities'))
})
test('reject unknown packages and stale approval or an active update',async()=>{
 for(const f of [fixture({...parallel,integrity:'wrong'}),fixture({...parallel,acceptedSurfaceHash:'extra'}),fixture({...parallel,version:'2027.1.1'}),fixture(null,{update:{},activeRun:{}}),fixture(null,{update:{},runStatusError:'unknown'}),fixture(null,{})]){
  await assert.rejects(f.invoke(request))
  assert.ok(!f.calls.flat().includes('plugins.install'))
 }
})
test('only the reviewed Lossless capability hash can be acknowledged',async()=>{
 const approved='2810596d702fd508142d494177e63e1bb820b8ffd46af4e06899d6fdfbbe6f41'
 for (const [widened,reviewToken] of [[true,approved],[false,'different'],[false,approved]]) {
  let attempts=0
  const f=fixture()
  await assert.rejects(maintain({action:'install',plugin:'lossless-claw'},args=>{
   if(args[2]!=='plugins.install')return f.run(args)
   attempts++
   const p=JSON.parse(args.at(-1))
   assert.equal(p.expectedIntegrity,'sha256-GF3l094yHPHnR3Rda/gC65G4CwDJeigkvL2e5/JoREw=')
   if(attempts===2)assert.equal(p.acknowledgeCapabilities.reviewToken,approved)
   return {ok:false,error:{details:{capabilityConsentCode:'PLUGIN_CAPABILITY_CONSENT_REQUIRED',
     pluginId:'lossless-claw',reviewToken,widened}}}
  },async()=>{}))
  assert.equal(attempts,widened||reviewToken!==approved?1:2)
 }
})
test('changed registry artifact and concurrent calls stop before install',async()=>{
 const f=fixture()
 await assert.rejects(maintain(request,f.run,async()=>{
  await assert.rejects(f.invoke(request))
  throw Error('registry mismatch')
 }))
 assert.ok(!f.calls.flat().includes('plugins.install'))
})
test('tool does not return CLI output on failure',async()=>{
 let tool
 plugin.register({registerTool:t=>{tool=t}})
 assert.equal((await tool.execute('id',{action:'unknown'})).details.ok,false)
})
test('tool is discoverable through the manifest',async()=>{
 const {readFileSync}=await import('node:fs')
 const m=JSON.parse(readFileSync(new URL('../files/agent-maintenance/openclaw.plugin.json',import.meta.url)))
 plugin.register({registerTool:t=>assert.ok(m.contracts.tools.includes(t.name))})
})

test('missing files are distinguished from a healthy pinned receipt',async()=>{
 const f=fixture(parallel)
 f.registry.current.plugins=[]
 const status=await f.invoke({action:'status'})
 assert.equal(status.packages[0].state,'missing files')
})
