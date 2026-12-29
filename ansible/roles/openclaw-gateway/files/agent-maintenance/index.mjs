import {updateCommand} from './command.mjs'
import {updates} from './updates.mjs'
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'

// Independent release pins are reviewed with the managed catalog. Never expose
// the host browser on isolated machines. Stock Parallel tracks the core build.
const parallel = new Map([
  ['2026.12.17','sha512-wW5XwvLyMmDcc3ceg1c1f5TyeY8Dsk1GxPngf4BvMy4pXcjnxyr5ICTS67PDSlwfJt33Pdk4AroGoqeDRDftOQ=='],
  ['2026.12.20','sha512-Ekh7/pgU8C2pQ8Unp2CFhKkJy5qiSNTX08BGw7qXRH/6iYKxtGdNk2uRhFyIhTpJ0YYSqBsxDNzEUhX+xwuRTA==']
])
const lossless = {
  name:'@martian-engineering/lossless-claw', version:'1.3.0', source:'clawhub',
  integrity:'sha256-GF3l094yHPHnR3Rda/gC65G4CwDJeigkvL2e5/JoREw=',
  digest:'185de5d3de321cf1e747745d6bf802eb91b80b00c97a2824bcbd9ee7f268444c',
  surface:'2810596d702fd508142d494177e63e1bb820b8ffd46af4e06899d6fdfbbe6f41'
}
const ids = ['parallel','lossless-claw']
const actions = ['status','install','repair']
const blocked = () => {throw new Error('Maintenance unavailable. Check package identity, permissions and update status.')}
async function cli(args) {
  let stdout
  try { ({stdout} = await promisify(execFile)('openclaw',args,{
    timeout:120000,maxBuffer:32*1024*1024,
    env:{...process.env,NO_COLOR:'1',npm_config_registry:'https://registry.npmjs.org/',OPENCLAW_CLAWHUB_URL:'https://clawhub.ai',CLAWHUB_URL:'https://clawhub.ai'}
  })) } catch (e) {
    if(args[2]!=='plugins.install') blocked()
    for(const stream of [e.stdout,e.stderr]) {
      try {
        const response=JSON.parse(stream)
        if(response.ok===false && response.error?.details) return response
      } catch { /* Never relay CLI errors to the model. */ }
    }
    blocked()
  }
  return args.includes('--json') ? JSON.parse(stdout) : stdout
}
function matches(p,r) {
  return r?.source===p.source && r.version===p.version && r.integrity===p.integrity &&
    r.acceptedSurfaceHash===p.surface && (p.source==='npm'
      ? r.resolvedName===p.name && r.resolvedVersion===p.version
      : r.clawhubUrl==='https://clawhub.ai' && r.clawhubPackage===p.name && r.clawpackSha256===p.digest)
}
async function verifyRelease(p) {
  const url = p.source==='npm'
    ? 'https://registry.npmjs.org/'+encodeURIComponent(p.name)+'/'+p.version
    : 'https://clawhub.ai/api/v1/packages/'+encodeURIComponent(p.name)+'/versions/'+p.version
  const res = await fetch(url,{redirect:'error',signal:AbortSignal.timeout(12000)})
  if (!res.ok) blocked()
  const data = await res.json()
  if (p.source==='npm') {
    if(data.name!==p.name || data.version!==p.version || data.dist?.integrity!==p.integrity) blocked()
  } else if(data.package?.name!==p.name || data.version?.version!==p.version ||
            data.version?.artifact?.sha256!==p.digest) blocked()
}
let busy=false
async function exclusive(fn) {
  if (busy) blocked()
  busy=true
  try { return await fn() } finally { busy=false }
}
export async function maintain(input, run=cli, verify=verifyRelease) {
  const {action,plugin}=input
  if (busy || !actions.includes(action) || Object.keys(input).some(k=>!['action','plugin'].includes(k))) blocked()
  const targeted=['install','repair'].includes(action)
  if(targeted ? !ids.includes(plugin) : plugin!==undefined) blocked()
  return exclusive(async()=>{
    const read=()=>run(['plugins','registry','--json'])
    const before=await read()
    if(!before?.current?.installRecords || !Array.isArray(before.current.plugins)) blocked()
    if(action!=='status') {
      const status=await run(['update','status','--json','--timeout','10'])
      if(!status?.update || status.activeRun || status.runStatusPending || status.runStatusError) blocked()
    }
    const version=(await run(['--version'])).trim().match(/^OpenClaw (\d+\.\d+\.\d+)(?:\s|$)/)?.[1]
    const integrity=parallel.get(version)
    if(!integrity && targeted) blocked()
    const packages=new Map([['lossless-claw',lossless],['parallel',{
      name:'@openclaw/parallel-plugin',version,source:'npm',integrity
    }]])
    const records=before.current.installRecords
    const rows=id=>before.current.plugins.filter(row=>row.pluginId===id)
    if(action==='status') return {registry:before.state,packages:ids.map(id=>({
      id, approvedVersion:integrity ? packages.get(id).version : null,
      state:records[id] ? (matches(packages.get(id),records[id]) ? (rows(id).length ? 'pinned':'missing files') : 'unmanaged') : (rows(id).length?'unmanaged':'absent')
    }))}
    const p=packages.get(plugin)
    const existing=records[plugin]
    const rowsBefore=rows(plugin)
    if(rowsBefore.length>1 || (existing ? !matches(p,existing) : rowsBefore.length>0)) blocked()
    if(action==='install' && existing && rowsBefore.length) return {plugin,changed:false,state:'already installed'}
    if(action==='repair' && !existing) blocked()
    await verify(p)
    const params={source:p.source, enable:false, mode:existing?'update':'install',
      expectedPluginId:plugin, expectedIntegrity:p.integrity,
      ...(p.source==='npm'?{spec:p.name+'@'+p.version,pin:true}:{packageName:p.name,version:p.version})}
    const apply=()=>run(['gateway','call','plugins.install','--timeout','90000','--json','--params',JSON.stringify(params)])
    const latest=await read()
    if(JSON.stringify(latest.current.installRecords[plugin])!==JSON.stringify(existing) ||
       JSON.stringify(latest.current.plugins.filter(row=>row.pluginId===plugin))!==JSON.stringify(rowsBefore)) blocked()
    let response=await apply()
    const consent=response?.error?.details
    // A first install or missing-file repair can acknowledge only the reviewed
    // surface of this immutable release. Never acknowledge a widening.
    if(p===lossless && response?.ok===false &&
       consent?.capabilityConsentCode==='PLUGIN_CAPABILITY_CONSENT_REQUIRED' &&
       consent.pluginId===plugin && !consent.widened &&
       consent.reviewToken===p.surface) {
      params.acknowledgeCapabilities={reviewToken:consent.reviewToken}
      response=await apply()
    }
    if(response?.ok!==true || response.plugin?.id!==plugin) blocked()
    const after=await run(['plugins','inspect',plugin,'--json'])
    if(!matches(p,after.install) || after.plugin?.id!==plugin ||
       after.plugin.status==='error' || (rowsBefore.length && after.plugin.enabled!==rowsBefore[0].enabled)) blocked()
    return {plugin,version:p.version,changed:true,enabled:after.plugin.enabled,
      restartRequired:response.restartRequired, generation:response.runtime?.generation}
  })
}
export default {
  id:'agent-maintenance', name:'Maintenance',
  description:'Check for plugin updates and approve them in chat.',
  register(api) {
    api.registerCommand(updateCommand({run:cli,exclusive,log:message=>api.logger.info(message)}))
    api.registerTool({
      name:'agent_maintenance',
      description:'Find plugin updates for you to review and approve in chat. Install or repair supported plugins.',
      parameters:{type:'object',additionalProperties:false,required:['action'],
        properties:{
          action:{type:'string',enum:[...actions,'check_updates'],
            description:'Use check_updates to list updates. Ask the user to run /pluginupdates review <id> in chat. Never submit approval commands. Use status before install or repair.'},
          plugin:{type:'string',enum:ids,description:'Required for install and repair. Omit for status and check_updates.'}
        }},
      async execute(_id,input) {
        let details
        try {
          if (input.action==='check_updates' && Object.keys(input).length===1) {
            details={packages:await updates(cli,undefined,api.config?.update?.channel)}
          } else details=await maintain(input)
        }
        catch { details={ok:false,message:'Could not verify maintenance. Check status before retrying. No automatic permission changes.'} }
        return {details,content:[{type:'text',text:JSON.stringify(details)}]}
      }
    })
  }
}
