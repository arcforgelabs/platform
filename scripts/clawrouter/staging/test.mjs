import test from 'node:test'
import assert from 'node:assert/strict'
import {stagingGate} from './gate.mjs'
import {readFileSync} from 'node:fs'
const page=readFileSync(new URL('dashboard.html',import.meta.url),'utf8')
const keys=await crypto.subtle.generateKey({name:'ECDSA',namedCurve:'P-256'},true,['sign','verify'])
const pub=await crypto.subtle.exportKey('jwk',keys.publicKey)
const env={CLAWROUTER_DEPLOY_ENV:'staging',CLAWROUTER_CONTENT_RETENTION_DEFAULT:'false',STAFF_KEY:JSON.stringify({...pub,kid:'test'}),STAGE_RELEASE:'fixture'}
const host='https://clawrouter-staging.arcforge.au'
const now=Math.floor(Date.now()/1000)
const claims={typ:'Bearer',iss:'https://prod-staff-keycloak.tail652898.ts.net:8443/realms/staff',azp:'clawrouter-staging',aud:'clawrouter-staging',sub:'owner',stage_holder:'owner',iat:now-5,exp:now+295}
const b64=x=>Buffer.from(JSON.stringify(x)).toString('base64url')
async function token(changes={},alg='ES256'){
 const body=b64({alg,kid:'test'})+'.'+b64({...claims,...changes})
 const sig=await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},keys.privateKey,Buffer.from(body))
 return 'Bearer '+body+'.'+Buffer.from(sig).toString('base64url')
}
const good=await token()
let hits=0
const router={fetch(r){hits++;assert.equal(r.url,host+'/v1/health');assert(!r.headers.has('authorization'));return Response.json({environment:'staging',ok:true,version:'test',observability:{requestContentRetentionDefault:false}})}}
const gate=stagingGate(router,page)
const get=(auth,path='/status',e=env,method='GET')=>gate.fetch(new Request(host+path,{method,headers:{authorization:auth}}),e,{})
test('staff policy rejects invalid credentials before touching router',async()=>{
 for(const change of [{sub:'other'},{stage_holder:null},{aud:'other'},{azp:'other'},{typ:'ID'},{iss:'https://customer'},{nbf:now+90},{iat:now+30},{exp:now-1},{exp:now+600}]){
   assert.equal((await get(await token(change))).status,403)
 }
 for(const bad of ['',good.slice(0,-5)+'aaaa',await token({},'none')])assert.equal((await get(bad)).status,403)
 for(const path of ['/v1/admin/policies','/v1/session','/v1/chat/completions','/status?a=1','/dashboard/home'])assert.equal((await get(good,path)).status,404)
 assert.equal((await get(good,'/status',env,'POST')).status,404)
 assert.equal((await get(good,'/status',{...env,CLAWROUTER_DEPLOY_ENV:'production'})).status,404)
 assert.equal(hits,0)
})
test('owner receives only safe fields',async()=>{
 const reply=await get(good)
 assert.equal(reply.headers.get('cache-control'),'no-store')
 assert.deepEqual(await reply.json(),{environment:'staging',version:'test',release:'fixture',retention:false})
 const shell=await get('','/dashboard')
 assert.match(shell.headers.get('content-security-policy'),/frame-ancestors 'none'/)
 assert(!page.includes('localStorage'))
 assert.match(page,/code_challenge_method:'S256'/)
})
if(process.env.TEST_WRAPPED) test('built Worker returns real staging health',async()=>{
 const {default:wrapped}=await import(process.env.TEST_WRAPPED)
 const response=await wrapped.fetch(new Request(host+'/status',{headers:{authorization:good}}),env,{waitUntil(){}})
 assert.equal(response.status,200)
 const result=await response.json()
 assert.equal(result.environment,'staging')
 if(process.env.EXPECT_VERSION)assert.equal(result.version,process.env.EXPECT_VERSION)
})

test('Workspace status checks its own application, viewer group and freshness independently of Staff',async t=>{
  const iss='https://arcforgelabs.cloudflareaccess.com'
  const alg={name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'}
  const pair=await crypto.subtle.generateKey({...alg,modulusLength:2048,publicExponent:new Uint8Array([1,0,1])},true,['sign','verify'])
  const jwk=await crypto.subtle.exportKey('jwk',pair.publicKey)
  const owner='fixture'
  const aud='1'.repeat(64)
  const candidate=stagingGate(router,page,{aud})
  let calls=0
  t.mock.method(globalThis,'fetch',async(url,init)=>{
    assert.equal(url,iss+'/cdn-cgi/access/certs')
    assert.equal(init.redirect,'error')
    assert(!init.headers)
    calls++
    return Response.json({keys:[{...jwk,kid:'fixture'}]})
  })
  const viewerEmail=name=>[name,"arcforge.au"].join("@")
  async function sign(change={}) {
    const body=b64({alg:'RS256',kid:'fixture'})+'.'+b64({iss,type:'app',aud:[aud],sub:owner,
      email:viewerEmail('one'),custom:{clawrouter_roles:['clawrouter-viewers']},iat:now-5,exp:now+895,...change})
    return body+'.'+Buffer.from(await crypto.subtle.sign(alg,pair.privateKey,Buffer.from(body))).toString('base64url')
  }
  const read=(value,path='/workspace',worker=candidate)=>worker.fetch(new Request(host+path,
    {headers:{'Cf-Access-Jwt-Assertion':value}}),env,{})
  const start=hits
  const valid=await sign()
  assert.equal((await read(valid,'/workspace',gate)).status,404)
  assert.equal((await read(valid,'/status')).status,403)
  assert.equal((await read(valid,'/workspace?extra')).status,404)
  assert.equal((await read(valid,'/v1/admin')).status,404)
  const denied=await read(good)
  assert.equal(denied.status,403)
  assert.match(await denied.text(),/fresh sign-in/)
  assert.equal(calls,0)
  for(const change of [{sub:''},{custom:null},{custom:{}},{custom:{clawrouter_roles:'clawrouter-admins'}},
    {custom:{clawrouter_roles:'clawrouter-viewers-other'}},{email:'another@example.invalid'},{aud:['console']},
    {aud:[aud,'other']},{type:'org'},{iss:'https://example.invalid'},{iat:now-310,exp:now+100},
    {exp:now-1},{nbf:now+100},{exp:now+1000}]){
    assert.equal((await read(await sign(change))).status,403)
  }
  assert.equal((await read(valid.slice(0,-8)+'aaaaaaaa')).status,403)
  assert.equal(hits,start)
  assert.deepEqual(await (await read(valid)).json(),{environment:'staging',version:'test',release:'fixture',retention:false})
  assert.equal(hits,start+1)
  const second={sub:'second',email:viewerEmail('two')}
  assert.equal((await read(await sign({...second,custom:{clawrouter_roles:['clawrouter-admins','clawrouter-viewers']}}))).status,200)
  assert.equal((await read(await sign({...second,custom:{clawrouter_roles:'clawrouter-viewers'}}))).status,200)
  assert.equal((await read(await sign({...second,custom:{clawrouter_roles:['clawrouter-admins']}}))).status,403)
  for(const roles of [['deployment-approvers'],['clawrouter-admins','deployment-approvers'],
    ['clawrouter-viewers','other'],['clawrouter-viewers','clawrouter-viewers']]){
    assert.equal((await read(await sign({...second,custom:{clawrouter_roles:roles}}))).status,403)
  }
  for(const roles of [['clawrouter-viewers','deployment-approvers'],
    ['deployment-approvers','clawrouter-admins','clawrouter-viewers']]){
    assert.equal((await read(await sign({...second,custom:{clawrouter_roles:roles}}))).status,200)
  }
  assert.equal(hits,start+5)
})
