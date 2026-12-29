import {localSecurity} from './vm-security.mjs'
import {vmAccessWrite,vmDirectory,prepareAccess} from './vm-access.mjs'
// Local console with isolated read receipts. Load Worker modules without deploying or contacting providers.
import { infrastructureReceipts } from './vm-usage.mjs'
import {randomBytes} from 'node:crypto'
import { createServer } from 'vite'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { localChatwoot } from './chatwoot.mjs'

export async function openConsole(dataDir,hub,supportLabEnabled=false,real=false,billingSnapshot,agents=false,sandboxCredits) {
  if (billingSnapshot && (dataDir || real || supportLabEnabled || hub || agents))
    throw Error('Billing Lab requires an isolated in-memory console')
  const started = Date.now()
  const vmAgents = process.argv.includes('--vm-agents')
  const security=vmAgents && localSecurity(started)
  const root = fileURLToPath(new URL('../../', import.meta.url))
  const server = await createServer({
    root,
    configFile: false,
    server: { middlewareMode: true, hmr: false, ws: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  })
  const load = (name) => server.ssrLoadModule('/worker/' + name + '.ts')
  const { testPools } = await load('pg/test-pool')
  const { pgData } = await load('db')
  const {readCustomize}=await load('customize/inventory')
  const { sessionActivity } = await load('account/session-activity')
  const topups = sandboxCredits && (await load('routes/credits')).creditsRoute(() => sandboxCredits)
  const routes = []
  for (const name of [
    'systems',
    'team',
    'tickets',
    'activity',
    'spend',
    'boxes',
    'support',
    'backups',
  ])
    routes.push(
      (await load('routes/' + name))[
        'handle' + name[0].toUpperCase() + name.slice(1)
      ]
    )
  const { creditLeftCents } = await load('claw-day')
  const { shadowRoute } = await load('routes/billing')
  routes.push(
    shadowRoute((env) => {
      const lookup = async (kind, key) => {
        const row = await one(
          'select body from fixture.service where account=$1 and path=$2',
          env.BILLING_SHADOW.split(':')[1],
          kind + '/' + key
        )
        if (!row) throw Error('No provider record')
        return row.body
      }
      return {
        session: (id) => lookup('session', id),
        subscription: (id) => lookup('subscription', id),
        invoice: (id) => lookup('invoice', id),
        invoices: (id) => lookup('invoices', id),
        profile: async (p) => {
          const { previewCard, ...profile } = await lookup('profile', p.customer)
          return { ...profile, canUpdate: Boolean(previewCard) }
        },
        openMethod: async (p) => '/api/accounts/' + p.accountId + '/billing/preview-card',
      }
    })
  )
  const kit=real?await import('./real-support.mjs'):null
  const pools = kit?await kit.localPools(load):await testPools(dataDir)
  const { pg } = pools
  const {withPrimary,replacePrimary}=await load('home-agent')
  const rows = async (sql, ...values) => (await pg.query(sql, values)).rows
  const one = async (...args) => (await rows(...args))[0]
  if (!(await one("select to_regclass('fixture.org') as org")).org)
    await pg.exec(
      readFileSync(new URL(vmAgents ? './vm-directory.sql' : './console-seed.sql', import.meta.url), 'utf8')
    )
  await pg.exec('CREATE TABLE IF NOT EXISTS fixture.home_agent(key text primary key, agent text not null)')
  if (vmAgents) {
    const owner = process.env.VM_OWNER_EMAIL
    if (!owner) throw Error('VM_OWNER_EMAIL required')
    // Upgrade the original local member alias once. Keep its UUID stable on restart.
    await pg.transaction(async tx=>{
      for(const [role,email] of [['owner',owner],['member',process.env.VM_MEMBER_EMAIL]]) {
        if(!email)continue
        const first=email.split('@')[0]
        const previous=role==='member'?(await tx.query("select uid from fixture.person where email=$1 and uid!='owner'",[email])).rows[0]?.uid:null
        const id=role==='owner'?'owner':previous && previous!=='member'?previous:crypto.randomUUID()
        await tx.query("insert into fixture.person values ($1,$2,'',$3) on conflict(uid) do update set email=excluded.email",[id,first[0].toUpperCase()+first.slice(1),email])
        if(previous==='member'){
          await tx.query("update fixture.membership set uid=$1 where uid='member'",[id])
          await tx.query("update fixture.preference set uid=$1 where uid='member'",[id])
          await tx.query("update fixture.presence set uid=$1 where uid='member'",[id])
          await tx.query("delete from fixture.person where uid='member'")
        }
        await tx.query('insert into fixture.membership select id,$1,$2 from fixture.org on conflict do nothing',[id,role])
      }
    })
    await prepareAccess(pg)
    await pg.exec(`
      insert into fixture.viewer values ('team','owner',false,false,null,false) on conflict do nothing;
      insert into fixture.preference select account,uid,category,true from fixture.membership cross join unnest(array['agent.ready','backup.failed','support.reply','billing','incident']) category where not exists(select 1 from fixture.preference);
    `)
    if(sandboxCredits) await pg.exec("INSERT INTO console.credit_accounts(account_id,metronome_customer_id,metronome_contract_id) VALUES ('c7k2mq','local-customer','local-contract') ON CONFLICT DO NOTHING")
  }
  const studioBilling = await sandboxCredits?.hasStudio?.()
  if (studioBilling) await pg.exec(`
    INSERT INTO console.credit_accounts(account_id,metronome_customer_id,metronome_contract_id)
      VALUES ('c235hc','studio-customer','studio-contract') ON CONFLICT(account_id) DO NOTHING;
  `)
  const preferences={
    get:async key=>(await one('select agent from fixture.home_agent where key=$1',key))?.agent??null,
    put:async (key,name)=>pg.query('insert into fixture.home_agent values ($1,$2) on conflict(key) do update set agent=excluded.agent',[key,name])
  }
  await pg.exec('CREATE TABLE IF NOT EXISTS fixture.agent_template(agent text primary key references fixture.agent, request_id uuid unique not null, avatar text, release jsonb not null)')
  if (!vmAgents) {
  if (agents) await pg.exec(`
    INSERT INTO fixture.agent(account,id,label,palette)
    VALUES ('c235hc','bst234','Pip','watermelon') ON CONFLICT DO NOTHING;
    INSERT INTO fixture.customize(agent,plugins,skills)
    VALUES ('bst234','{}','{}') ON CONFLICT DO NOTHING;
  `)
  // Legacy agents own a gateway unless they share another agent's host.
  await pg.exec(`
    ALTER TABLE fixture.agent ADD COLUMN IF NOT EXISTS host_id text REFERENCES fixture.agent(id);
    INSERT INTO fixture.agent(account,id,label,palette,host_id)
    SELECT account,'bnv789','Nova','watermelon',id FROM fixture.agent WHERE id='bef456' AND account='c7k2mq'
    ON CONFLICT DO NOTHING;
    INSERT INTO fixture.customize(agent,plugins,skills)
    SELECT id,'{}','{Research notes}' FROM fixture.agent WHERE id='bnv789' AND host_id='bef456'
    ON CONFLICT DO NOTHING;
  `)
  await pg.exec(`
    ALTER TABLE fixture.customize ADD COLUMN IF NOT EXISTS blocked text[] NOT NULL DEFAULT '{}';
    ALTER TABLE fixture.customize ADD COLUMN IF NOT EXISTS model text;
    CREATE TABLE IF NOT EXISTS fixture.tool_catalog(kind text,ref text,data jsonb,primary key(kind,ref));
  `)
  await pg.exec(`insert into fixture.tool_catalog
    select kind,ref,jsonb_build_object('kind',kind,'ref',ref,'label',ref)
    from (select 'plugin' as kind,unnest(plugins) as ref from fixture.customize
    union select 'skill',unnest(skills) from fixture.customize) seeded
    where ref not like '@%' on conflict do nothing`)

  const localPlugins=[
    ['GitHub','Review repositories, pull requests and issues.','Development',['Repositories','Pull requests','Issues']],
    ['Slack','Connect channels, direct messages and app events.','Channels',['Channels','Direct messages','App events']],
    ['Calendar','View events and coordinate meeting times.','Scheduling',['Events','Availability']],
    ['Google Drive','Find and organise files in Google Drive.','Productivity',['Files','Folders']],
    ['Sheets','Read and update spreadsheet data.','Productivity',['Spreadsheets','Cell ranges']]
  ]
  for(const [ref,summary,category,capabilities] of localPlugins){
    await pg.query("update fixture.tool_catalog set data=data || $2::jsonb where kind='plugin' and ref=$1",[ref,JSON.stringify({summary,categories:[category],capabilities:capabilities.map(name=>({name}))})])
  }
  }
  const models=['Gateway default','Claude Sonnet 4.5','GPT-5 mini','Gemini 2.5 Flash']
  const data = pgData(pools, async (id) =>
    (await rows('select id from fixture.agent where account=$1'+(agents?'':' and host_id is null'), id)).map(
      (a) => a.id
    )
  )
  const agentLab=agents ? await (await import('./agent-lab.mjs')).createAgentLab({load,data,pg,system:pools.system}) : null
  const json = Response.json
  const missing = () => json({ error: 'Not found' }, { status: 404 })
  if (kit) await pg.exec('CREATE TABLE IF NOT EXISTS fixture.support_photo(uid text primary key references fixture.person, png bytea NOT NULL CHECK(octet_length(png) <= 32768))')
  async function profilePhoto(account, uid) {
    const photo = await one('SELECT encode(png,\'hex\') AS bytes FROM fixture.support_photo JOIN fixture.membership USING(uid) WHERE account=$1 AND uid=$2',account,uid)
    return photo?.bytes?.startsWith('89504e470d0a1a0a') ? Buffer.from(photo.bytes,'hex').toString('base64') : null
  }
  const desk = kit?await kit.realChatwoot(load,data,profilePhoto):await localChatwoot(pg, load, data)
  const lab = supportLabEnabled ? await (await load('routes/support-lab.fixture')).supportLab('cstaf0','blab01',new Map()) : null
  if (lab) await lab.runtime.bindAgent('cstaf0','blab01')
  if (real && lab) await desk.listen(ticket => read(
    new URL('/api/staff/tickets/'+ticket+'/draft-note','http://127.0.0.1:32886'),
    'staff', {method:'POST',headers:{'content-type':'application/json'},body:'{}'}
  ),lab.runtime)
  async function read(url, mode, init) {
    const securityWrite=vmAgents&&init?.method==='POST'&&['/api/me/account/action','/api/me/account/unlink','/api/me/account/sign-out'].includes(url.pathname)
    const accessWrite=vmAgents && init && vmAccessWrite(init.method,url.pathname)
    const setting = vmAgents && init?.method==='PUT' && /^\/api\/(?:accounts\/(c[a-z0-9]{5})\/(name|preferences)|me\/account\/(name))$/.exec(url.pathname)
    const renameRoute=agentLab && /^\/api\/claws\/[bc][a-z0-9]{5}\/(?:label|avatar)$/.test(url.pathname) && init?.method==='PUT'
    const primaryRoute=/^\/api\/accounts\/(c[a-z0-9]{5})\/primary-agent$/.exec(url.pathname)
    const noteRoute = lab && /^\/api\/staff\/tickets\/(s[0-9a-hjkmnp-tv-z]{9})\/draft-note$/.exec(url.pathname)
    if (noteRoute && mode !== 'staff') return missing()
    if (
      init && !securityWrite && !accessWrite && !setting && !(topups && init.method==='POST' && url.pathname==='/api/accounts/c7k2mq/topups') &&
      !renameRoute && !(primaryRoute && init.method==='PUT') && !(noteRoute && init.method==='POST') && !(init.method==='POST' && /^\/api\/accounts\/c[a-z0-9]{5}\/(?:billing\/(?:preview-card|portal)|customize|template-agents|tickets(?:\/s[a-z0-9]{9}\/messages)?)$/.test(url.pathname)) &&
      (init.method !== 'PUT' ||
        !/^\/api\/accounts\/c[a-z0-9]{5}\/tickets\/s[a-z0-9]{9}(?:\/read)?$/.test(
          url.pathname
        ))
    )
      return missing()
    if (vmAgents && (mode !== 'team' || !agentLab)) return missing()
    if (url.pathname.includes('/tickets') && !real) await desk.reconcile()
    const path = url.pathname
    const viewer = await one(
      "select v.*,p.email,p.first,p.last,concat_ws(' ',p.first,p.last) as name from fixture.viewer v join fixture.person p using(uid) where mode=$1",
      mode
    )
    if (!viewer) return missing()
    const { uid, email, name, first, last, staff, pilot } = viewer
    const identity = { uid, email, name }
    const accounts = await rows(
      'select id,name,role,shadow from fixture.org join fixture.membership on id=account where uid=$1 and ($2::text is null or id=$2) and not $3 order by id desc',
      uid,
      viewer.only_org,
      viewer.unassigned
    )
    if(vmAgents && sandboxCredits) {
      const primary=accounts.find(a=>a.id==='c7k2mq')
      if(primary) primary.shadow='test:c7k2mq:cus_local'
    }
    if (studioBilling) {
      const studio = accounts.find(a=>a.id==='c235hc')
      if (studio) studio.shadow='test:c235hc:cus_studio'
    }
    const team = async (id) =>
      rows(
        "select uid,email,concat_ws(' ',first,last) name,role from fixture.person join fixture.membership using(uid) where account=$1 and ($2=false or uid=$3)",
        id,
        mode === 'solo',
        uid
      )
    let all = await rows(
      `select a.id,a.label,a.palette,a.account,t.avatar,h.id as host,h.users,h.status,h.metrics,h.retention,h.last_backup
       from fixture.agent a
       join fixture.agent h on h.id=coalesce(a.host_id,a.id) and h.account=a.account and h.host_id is null
       left join fixture.agent_template t on t.agent=a.id
       join fixture.membership m on m.account=a.account
       where a.account=any($1::text[]) and m.uid=$2 and (m.role<>'member' or $2=any(h.users)) order by a.id`,
      accounts.map((a) => a.id),
      uid
    )
    // The local dashboard provides gateway-wide operator access.
    const labOwner = id => agentLab && accounts.some(a => a.id === id && a.role === 'owner')
    // Only the lab's local account grants are shared with fixture mode.
    // Never serve example telemetry, tickets, billing or inventory as live data.
    if (vmAgents) {
      all = all.filter(a => agentLab.mapped(a) && labOwner(a.account))
      if(path==='/api/me/openclaw-release'){
        const {version,at}=JSON.parse(readFileSync('/run/arc-console-release/latest.json','utf8'))
        return Date.now()-at<86400000?json({version}):missing()
      }
      if (path === '/api/session') return json({uid})
      if(setting) {
        const input=JSON.parse(init.body)
        if(setting[3]==='name') {
          if(typeof input.name!=='string'||!input.name.trim()||input.name.length>80) return missing()
          await pg.query("update fixture.person set first=$1,last='' where uid=$2",[input.name.trim(),uid])
          return json({name:input.name.trim()})
        }
        if(!labOwner(setting[1])) return missing()
        if(setting[2]==='name') {
          if(typeof input.name!=='string'||!input.name.trim()||input.name.length>80) return missing()
          const saved=await one('update fixture.org set name=$1 where id=$2 and name=$3 returning name',input.name.trim(),setting[1],input.expectedName)
          return saved?json(saved):json({error:'Name changed'},{status:409})
        }
        if(input.channel!=='email'||typeof input.enabled!=='boolean') return missing()
        const saved=await one('update fixture.preference set enabled=$1 where account=$2 and uid=$3 and category=$4 and xmin::text=$5 returning enabled',input.enabled,setting[1],uid,input.category,input.preferenceRevision)
        return saved?json(saved):json({error:'Preference changed'},{status:409})
      }
      if(securityWrite||path==='/api/me/account'||path==='/api/me/account/action')return security(url,init,{firstName:first,lastName:last,email})
      if(path==='/api/accounts/c7k2mq/topups' && topups && labOwner('c7k2mq')) return topups(new Request(url,init),{url,identity,dir:{roleOf:async(id,user)=>id==='c7k2mq'&&user===uid?'owner':undefined}})

      if (path === '/api/me' || /\/(agents|customize|team|boxes|tickets)$/.test(path)) {
        const live = await agentLab.list(all.map(a=>({name:a.id,label:a.id,account:a.account})))
        all=all.map((a,i)=>({...a,label:live[i].label,status:live[i].status}))
      }
      if (path === '/api/me') return json({
        uid, name, firstName:first,email, accountsUrl:null,localStaging:true, inventoryAccount:accounts[0]?.id,inventoryAccounts:accounts.map(a=>a.id),
        accountFeatures:Object.fromEntries(accounts.map(a=>[a.id,{preferences:true,activity:{agents:all.filter(c=>c.account===a.id).map(c=>({id:c.id,name:c.label||c.id}))}}])),
        accounts: accounts.filter(a => all.some(c => c.account === a.id))
          .map(({id, role,name}) => ({id, role,name})),
      })
      if (path === '/api/me/claws') {
        const scoped = await withPrimary(preferences, uid, all.map(a => ({
          name:a.id, computerId:a.host, account:a.account, label:a.id, url:'',
          appearance:{style:'lobster',palette:'crimson'},
        })))
        const live = await agentLab.list(scoped)
        const {observation}=await import('./vm-observations.mjs')
        return json({claws:await Promise.all(live.map(async c => ({
          ...c,version:await observation(c.computerId).then(r=>r.version).catch(()=>undefined),
          url:c.url ? url.origin+'/api/preview/open/'+c.name : ''
        })))})
      }
      const inventoryRoute = /^\/api\/accounts\/(c[a-z0-9]{5})\/(agents|customize)$/.exec(path)
      if (inventoryRoute && !init) {
        const { vmCustomize } = await import('./vm-customize.mjs')
        return vmCustomize({url, accountId:inventoryRoute[1], actorId:uid, all, agentLab})
      }
      if (path === '/api/backups' || accounts.some(a => path === '/api/accounts/'+a.id+'/local-gateways')) return json([])
      const resource = /^\/api\/accounts\/(c[a-z0-9]{5})\/(.*)$/.exec(path)
      const scope = resource && accounts.find(a=>a.id===resource[1])
      if(scope && resource[2]==='systems' && !init)
        return (await import('./vm-observations.mjs')).systems(scope.id,all.filter(a=>a.account===scope.id))
      if(scope && resource[2]==='billing/statement' && !init && sandboxCredits && (scope.id==='c7k2mq'||studioBilling))
        return json(await sandboxCredits.statement(scope.id))
      if(scope && resource[2]==='billing/funding' && !init && sandboxCredits && (scope.id==='c7k2mq'||studioBilling)) {
        const funding=await sandboxCredits.funding(scope.id)
        const now=Date.now()
        return json({accountId:scope.id,currency:'AUD',revision:'sandbox-'+funding.availableE8,asOf:now,expiresAt:now+30000,state:'verified',checkout:'sandbox',...funding})
      }
      const admitted = scope && (accessWrite || /^tickets(?:\/s[a-z0-9]{9}(?:\/(messages(?:\/[1-9][0-9]*\/image)?|read))?)?$/.test(resource[2]) ||
        (!init && /^(team|boxes|activity|session-activity|preferences|billing\/(usage|funding)|spend)$/.test(resource[2])))
      if (!admitted && path!=='/api/me/account' && !renameRoute && !primaryRoute && !path.startsWith('/api/preview/open/')) return missing()
    }
    if (agentLab && path.startsWith('/api/preview/open/'))
      return agentLab ? agentLab.launch(path.slice('/api/preview/open/'.length), all.filter(a=>labOwner(a.account))) : missing()
    if(primaryRoute)return replacePrimary(new Request(url,init),preferences,uid,primaryRoute[1],all.map(a=>({name:a.id,account:a.account})))
    const agentTarget = a => ({
      agentId: a.id, upstreamAgentId: a.host===a.id?'main':a.id,
      computerId:a.host,gatewayId:a.host,generation:1,
    })
    const list = (id) => all.filter((a) => a.account === id)
    const provider = async (account, key) =>
      (
        await one(
          'select body from fixture.service where account is not distinct from $1 and path=$2',
          account,
          key
        )
      )?.body
    const group = async (account, path) =>
      (await provider(account, 'group/' + path)) ?? []
    const dir = {
      accountsOf: async (user) => (user === uid ? accounts : []),
      supportGrant: async (account, box) =>
        (
          await one(
            'select body from fixture.service where account=$1 and path=$2',
            account,
            'support/' + box
          )
        )?.body ?? null,
      roleOf: async (id, user) =>
        accounts.find((a) => a.id === id && uid === user)?.role,
      members: team,
      signinRule: async (account) =>
        (await provider(account, 'signinRule')) ?? 'none',
      invitations: async (account) =>
        (await provider(account, 'invitations')) ?? [],
      groupMemberIds: group,
      inGroup: async (account, user, path) =>
        (await group(account, path)).includes(user),
      boxUsers: async (id, box) =>
        (await team(id)).filter(
          (m) =>
            m.role === 'owner' ||
            list(id)
              .find((a) => a.id === box)
              ?.users.includes(m.uid)
        ),
    }
    if(vmAgents)Object.assign(dir,vmDirectory({pg,one,rows}))
    const claws = {
      get: async (key) =>
        key === 'claws'
          ? JSON.stringify(
              all.filter(a=>a.id===a.host).map((a) => ({
                name: a.id,
                label: a.label,
                hostname: vmAgents ? a.host + '.localhost' : a.id + '.example.test',
                account: a.account,
                status: a.status,
              }))
            )
          : null,
    }
    const match = path.match(/^\/api\/accounts\/([^/]+)\/(.+)$/)
    const account = accounts.find((a) => a.id === match?.[1])
    if (match && !account) return missing()
    const resource = match?.[2],
      id = account?.id
    const sandboxAccount = sandboxCredits && (id === 'c7k2mq' || (studioBilling && id === 'c235hc'))
    if (studioBilling && id==='c235hc' && resource==='billing/statement') {
      if (account.role!=='owner' || (init?.method ?? 'GET')!=='GET') return missing()
      return json(await sandboxCredits.statement(id))
    }
    if (sandboxAccount && (resource.startsWith('billing/statement/') ||
      ['billing/portal','billing/preview-card','billing/reconciliation'].includes(resource))) return missing()
    if (resource === 'billing/preview-card' && init?.method === 'POST') {
      if (account.role !== 'owner' || !account.shadow || init.body !== '{}') return missing()
      const changed = await one(
        "update fixture.service set body = body || jsonb_build_object('card',body->'previewCard','previewCard',body->'card') where account=$1 and path=$2 and body ? 'previewCard' returning account",
        id, 'profile/' + account.shadow.split(':')[2]
      )
      return changed ? json({ updated: true }) : missing()
    }
    if(resource==='template-agents' && init?.method==='POST'){
      if(account.role!=='owner')return missing()
      const invalid=()=>json({error:'Invalid template or identity'},{status:400})
      let body
      try{body=JSON.parse(init.body)}catch{return invalid()}
      const {template,version,name:label,avatar,requestId}=body??{}
      if(typeof label!=='string'||!label.trim()||label.length>40||
         typeof template!=='string'||typeof version!=='string'||typeof avatar!=='string'||
         typeof requestId!=='string'||!/^([a-f0-9]{8}-)([a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(requestId))return invalid()
      let release
      if(hub?.list){
        const selected=(await hub.list()).find(t=>t.id===template&&t.version===version)
        if(!selected)return missing()
        release=await hub.detail(selected)
      }else{
        const path='/api/preview/clawhub-templates?'+new URLSearchParams({id:template,version})
        const row=await one("select data from fixture.catalog where path=$1 and mime='application/json'",path)
        if(!row)return missing()
        release=JSON.parse(Buffer.from(row.data).toString()).template
      }
      if(!release?.usable||release.id!==template||release.version!==version||!release.soul||!Array.isArray(release.dependencies))return invalid()
      if(avatar && avatar!==release.icon && !/^(?:\/lobsterdex\/[a-z0-9-]+\.svg$|data:image\/png;base64,|data:image\/svg\+xml,%3Csvg)/.test(avatar))return invalid()
      const existing=await one('select agent,account from fixture.agent_template join fixture.agent on agent=id where request_id=$1',requestId)
      if(existing)return existing.account===id?json({agent:existing.agent}):missing()
      const refs=kind=>[...new Set(release.dependencies.filter(d=>d.kind===kind).map(d=>d.ref))]
      const agent='b'+randomBytes(3).toString('hex').slice(0,5)
      await pg.transaction(async tx=>{
        await tx.query("insert into fixture.agent(account,id,label,palette,users) values ($1,$2,$3,'crimson','{}')",[id,agent,label.trim()])
        await tx.query("insert into fixture.customize(agent,plugins,skills) values ($1,$2,$3)",[agent,refs('plugin'),refs('skill')])
        await tx.query('insert into fixture.agent_template(agent,request_id,avatar,release) values ($1,$2,$3,$4)',[agent,requestId,avatar,JSON.stringify(release)])
      })
      return json({agent})
    }
    // Authorise against the gateway, but identify the selected agent in Chatwoot.
    const creatingTicket = account && resource === 'tickets' && init?.method === 'POST'
    let ticketAgent
    if (creatingTicket) {
      let request
      try { request = JSON.parse(init.body) } catch { return json({error:'Invalid request'},400) }
      const agent = list(id).find(a => a.id === request?.box)
      if (agent) {
        ticketAgent = {id:agent.id, name:agent.label}
        init = {...init, body: JSON.stringify({...request,box:agent.host})}
      }
    }
    const ctx = {
      url,
      dir,
      identity,
      claws,
      data,
      sharedUsage: sandboxAccount && vmAgents ? async scope => {
        if(scope.account !== id) throw Error('Wrong billing account')
        return [...await sandboxCredits.sharedUsage(scope), ...infrastructureReceipts(scope,all)]
      } : sandboxAccount ? sandboxCredits.sharedUsage : ({account,customer,contract,start,end}) => rows(
        `select contract,event,pending,meter,quantity::float8 as quantity
        from fixture.usage_event join fixture.meter using(account,day,meter)
        where account=$1 and contract=$2 and event->>'customer_id'=$3 and day between $4 and $5
        order by day desc, case when meter='r2_gb_month' then 0 else 1 end, meter`,
        account,contract,customer,start,end
      ),
      chatwootClaims: desk.config,
      provisionInChatwoot:real,
      syncStatusInChatwoot:real,
      checkout: {
        BILLING_SHADOW: account?.shadow,
        BILLING_SANDBOX_PORTAL: 'bpc_preview',
        BILLING_RATED_USAGE: 'enabled',
      },
    }
    if (resource === 'topups') {
      if (!topups || id !== 'c7k2mq') return missing()
      return topups(new Request(url, init), ctx)
    }
    if(renameRoute)return agentLab.rename(new Request(url,init),ctx,all)
    const detailsRoute = /^\/api\/staff\/tickets\/(s[0-9a-hjkmnp-tv-z]{9})\/support-details$/.exec(path)
    if (detailsRoute) {
      if (!real || !lab || !staff || mode !== 'staff' || init) return missing()
      const details = await desk.details(detailsRoute[1], lab.runtime).catch(() => null)
      return details ? json(details) : missing()
    }
    if (noteRoute && staff) {
      // Only the synthetic staff viewer can use the test broker. Nothing is sent to a remote desk.
      if (!init) {
        const note = real?await desk.note(noteRoute[1]):await one(`SELECT m.id,m.content FROM chatwoot.messages m
          JOIN chatwoot.conversations c ON c.display_id=m.conversation_id
          JOIN console.support_chatwoot_delivery d ON d.draft_note_id=m.id
          WHERE c.ticket_id=$1 AND m.private AND m.direction=1 ORDER BY m.id DESC LIMIT 1`, noteRoute[1])
        return note ? json({private:true,...note}) : missing()
      }
      ctx.staffAccount='cstaf0'
      ctx.draftPortal={slug:'lab',locale:'en'}
      ctx.supportRuntime=real?desk.runtime(lab.runtime,noteRoute[1]):lab.runtime
      ctx.dir={...dir,roleOf:async (org,user)=>org==='cstaf0' && user===uid?'owner':real?
        (await one('select role from fixture.membership where account=$1 and uid=$2',org,user))?.role:dir.roleOf(org,user)}
      ctx.claws={get:async key=>key==='claws'?JSON.stringify([...JSON.parse(await claws.get(key)),
        {name:'blab01',label:'Support Lab',account:'cstaf0',hostname:'lab.example'}]):null}
      const {supportDraft}=await load('routes/support-draft')
      return await supportDraft(new Request(url,init),ctx) ?? missing()
    }
    if (account || path.startsWith('/api/claws/') || path === '/api/backups') {
      // The local wallet reader owns funding. The production route only admits dev credit.
      for (const route of resource==='billing/funding' ? [] : routes) {
        const res = await route(new Request(url, init), ctx)
        // Keep shadowRoute's account, permission and review gates. Replace
        // the entire observed demo statement, including its sample profile.
        if (sandboxAccount && resource === 'billing/statement' && res?.ok) {
          const authorized = await res.json()
          if (authorized.state !== 'observed' || authorized.accountId !== id)
            return json({state:'review'})
          return json(await sandboxCredits.statement(id))
        }
        if (creatingTicket && res?.ok) {
          const {ticket} = await res.clone().json()
          await desk.deliver(ticket.id, ticketAgent)
        }
        if(res?.ok && init?.method==='PUT' && /^tickets\/s[0-9a-z]{9}$/.test(resource)) await desk.syncTitle(resource.split('/')[1])
        if(res?.status===201 && path.endsWith('/messages')) await desk.deliver(path.split('/').at(-2))
        if(real && res?.ok && init && resource?.startsWith('tickets/')) await desk.syncStatus()
        if (res) return res
      }
    }
    if (path === '/api/session') return json({ uid })
    if (path === '/api/me') {
      const integrations = await rows(
        'select account,name,description from fixture.integration where account=any($1::text[])',
        accounts.map((a) => a.id)
      )
      return json({
        ...identity,
        firstName: first,
        accounts: accounts.map(({ id, name, role }) => ({ id, name, role })),
        staff,
        staffRole: staff ? 'admin' : null,
        pilotAccount: pilot ? viewer.only_org : undefined,
        accountsUrl: null,
        accountFeatures: Object.fromEntries(
          accounts.map((a) => [
            a.id,
            {
              integrations: integrations.filter((i) => i.account === a.id),
              preferences: true,
              activity: {
                agents: list(a.id).map((x) => ({ id: x.id, name: x.label })),
              },
            },
          ])
        ),
      })
    }
    if (path === '/api/me/account')
      return json({
        profile: { email, firstName: first, lastName: last },
        sessions: (await provider(null, 'sessions/' + uid)) ?? [],
        methods: (await provider(null, 'methods/' + uid)) ?? [],
        linked: (await provider(null, 'linked/' + uid)) ?? [],
      })
    if (path === '/api/me/claws') {
      const visible=await withPrimary(preferences,uid,all.map((a) => ({
          name: a.id,
          label: a.label,
          account: a.account,
          url: 'https://' + a.id + '.example.test',
          status: a.status ?? undefined,
          connection: a.status === 'online' ? 'connected' : 'unknown',
          appearance: { style: 'lobster', palette: a.palette, avatar:a.avatar||undefined },
          checks: [
            {
              at: new Date().toISOString(),
              state: a.status === 'online' ? 'ok' : 'unknown',
            },
          ],
        })))
      const live=agentLab ? await agentLab.list(visible) : visible
      return json({claws:live.map((c,i)=>labOwner(c.account) && c.url.startsWith('http://127.0.0.1:') ? {...c,url:url.origin+'/api/preview/open/'+c.name} : {...c,url:visible[i].url})})
    }

    if (path.startsWith('/api/preview/clawhub-template')) {
      const key = path + (url.search ? '?' + url.searchParams.toString() : '')
      const row = await one(
        'select mime,data from fixture.catalog where path=$1',
        key
      )
      return row
        ? new Response(row.data, {
            headers: {
              'content-type': row.mime,
              'x-content-type-options': 'nosniff',
            },
          })
        : missing()
    }
    if (resource === 'preferences')
      return json({
        preferences: await rows(
          'select category,uid as "recipientId",account as "accountId",enabled,\'email\' as channel,xmin::text as "preferenceRevision" from fixture.preference where account=$1 and uid=$2',
          id,
          uid
        ),
      })

    if (resource === 'session-activity') {
      let partial=false
      const summaries = new Map()
      let online = []
      const route = sessionActivity({
        enabled: true,
        async read(accountId, actorId, from, until) {
          const members = await team(accountId)
          const observedAt = Date.now()
          const agents = list(accountId)
          const observed = vmAgents ? await (await import('./vm-observations.mjs')).observations(agents,from,until) : null
          partial = observed?.partial ?? false
          const history = observed?.rows ?? await rows(
            'select agent,at_ms,uid,status,title,preview from fixture.session where agent=any($1::text[]) and at_ms>=$2 and at_ms<$3',
            agents.map((a) => a.id),
            from,
            until
          )
          for(const r of history) summaries.set(r.agent+'-'+r.at_ms,r)
          online=await rows('select uid, floor(extract(epoch from online_since)*1000)::bigint as since from fixture.presence where account=$1 and uid=any($2::text[]) and now()>=online_since and now()<online_until', accountId,members.map(m=>m.uid))
          return {
            observedAt,
            canSeeMember: (user) => members.some((m) => m.uid === user),
            sessions: history.map((r) => ({
              accountId,
              sessionId: r.id ?? r.agent + '-' + r.at_ms,
              target: {
                scope: 'agent',
                ...agentTarget(agents.find(a=>a.id===r.agent)),
              },
              actor: vmAgents ? {kind:'unknown'} : { kind: 'member', uid: r.uid },
              lastActivity: r.at_ms,
              retainedUntil: r.at_ms + 90 * 86400000,
              status: r.status,
              currentUntil: r.at_ms,
            })),
            scopeFor(target) {
              if (!agents.some((a) => a.id === target.agentId)) return null
              const revision = String(observedAt)
              return {
                access: {
                  ...target,
                  accountId,
                  actorId,
                  version: 1,
                  grantRevision: revision,
                  organisationRole: account.role,
                  expiresAt: observedAt + 60000,
                  capabilities: ['discover'],
                },
                inventory: {
                  accountId,
                  version: 1,
                  inventoryRevision: revision,
                  computer: target,
                  agents: [target],
                  pairedNodeIds: [],
                  observedAt,
                },
              }
            },
          }
        },
      })
      // Enrich only rows returned by the scoped Worker. Never expose raw conversation bodies.
      const response=await route(new Request(url),ctx)
      if(!response.ok) return response
      const page=await response.json()
      for(const row of page.sessions){
        const source=summaries.get(row.sessionId)
        if(source && source.uid===row.memberId){
          row.title=source.title
          row.preview=source.preview
        }
      }
      return json({...page,online,...(partial?{partial:true}:{})})
    }
    if(resource==='customize'){
      if(init?.method==='POST'){
        if(!['owner','admin'].includes(account.role))return missing()
        let body
        try{body=JSON.parse(init.body)}catch{return missing()}
        const a=list(id).find(a=>a.id===body?.agent)
        if(!a || body.gateway!==a.host || typeof body.ref!=='string' || body.ref.length>200)return missing()
        const {kind,ref,on}=body
        if(kind==='model' && models.includes(ref)){
          await pg.query('update fixture.customize set model=$2 where agent=$1',[a.id,ref])
        }else if(kind==='access' && typeof on==='boolean'){
          const result=await pg.query('update fixture.customize set blocked=case when $3 then array_remove(blocked,$2) else array_append(array_remove(blocked,$2),$2) end where agent=$1 and $2=any(select unnest(plugins) from fixture.customize where agent=$4) returning agent',[a.id,ref,on,a.host])
          if(!result.rows.length)return missing()
        }else if((kind==='skill'||kind==='plugin') && typeof on==='boolean'){
          if(on&&ref.startsWith('@')){
            const tool=hub?.offered(kind,ref)
            if(!tool)return missing()
            await pg.query('insert into fixture.tool_catalog(kind,ref,data) values ($1,$2,$3) on conflict(kind,ref) do update set data=excluded.data',[kind,ref,JSON.stringify(tool)])
          }
          const key=kind==='plugin'?a.host:a.id
          const field=kind==='plugin'?'plugins':'skills'
          const result=await pg.query(`update fixture.customize set ${field}=case when $3 then array_append(${field},$2) else array_remove(${field},$2) end where agent=$1 and (($3 and not ($2=any(${field})) and exists(select 1 from fixture.tool_catalog where kind=$4 and ref=$2)) or (not $3 and $2=any(${field}))) returning agent`,[key,ref,on,kind])
          if(!result.rows.length)return missing()
        }else return missing()
        return json({ok:true})
      }
      const p=url.searchParams
      const agent=list(id).find(a=>a.id===p.get('agentId'))
      if(!agent)return missing()
      const record=await one('select * from fixture.customize left join fixture.agent_template using(agent) where agent=$1',agent.id)
      if(!record)return missing()
      const host={computerId:agent.host,gatewayId:agent.host,generation:1}
      const target={...agentTarget(agent),scope:'agent'}
      const gateway=await one('select plugins from fixture.customize where agent=$1',agent.host)
      const now=Date.now()
      const base={version:1,accountId:id}
      const access={...base,...host,actorId:uid,grantRevision:id,capabilities:['discover','agent.open',...(account.role==='member'?[]:['agent.edit'])],expiresAt:now+360000}
      const report={...base,revision:id,observedAt:now,target}
      const view=readCustomize({...base,enabled:true,now,actorId:uid,access,inventory:{...base,computer:host,agents:[target]},reports:{
        plugins:{...report,target:{...host,scope:'gateway'},data:gateway.plugins.map(id=>({id,bundled:false,enabled:true,status:'loaded',restartRequired:false}))},
        skills:{...report,data:record.skills.map(id=>({id,origin:'workspace',eligible:true,missingRequirements:0}))},
        profile:{...report,data:{name:agent.label,defaults:{skills:record.skills},overrides:{}}}
      }},{...Object.fromEntries(p),scope:'agent',generation:Number(p.get('generation'))})
      return view.ok?json({...view,localTools:{catalog:(await rows("select data from fixture.tool_catalog where ref not like '@%' or (kind='plugin' and ref=any($1::text[])) or (kind='skill' and ref=any($2::text[])) order by data->>'label'",gateway.plugins,record.skills)).map(row=>row.data),models,model:record.model??models[0],blocked:record.blocked},appliedTemplate:record.release??undefined,accountId:id,actorId:uid,grantRevision:id,expiresAt:access.expiresAt}):missing()
    }
    if (resource === 'agents' && (pilot||url.searchParams.get('view')==='customize')) {
      const agents = list(id).map((a) => ({
        ...agentTarget(a),
        label:a.label,
        canOpen: true,
      }))
      return json({
        accountId: id,
        actorId: uid,
        grantRevision: id,
        expiresAt: Date.now() + 360000,
        customize: true,
        agents,
        machines: list(id).filter(a=>a.id===a.host).map((a) => ({
          target: {
            computerId: a.id,
            gatewayId: a.id,
            generation: 1,
            nodeId: null,
          },
          agents: agents.filter(item=>item.computerId===a.id).map(item=>({agentId:item.agentId,upstreamAgentId:item.label})),
          metrics: a.metrics,
          backup: a.last_backup ? {retentionDays:a.retention,lastSuccess:a.last_backup.getTime()}:null,
          desktop: null,
        })),
      })
    }
    if (
      resource === 'billing/funding' ||
      resource === 'billing/compute-estimate'
    ) {
      if (account.role !== 'owner') return missing()
      const row = await one(
        'select wallet,rate from fixture.funding where account=$1',
        id
      )
      const asOf = Date.now()
      if (resource === 'billing/compute-estimate')
        return row?.rate
          ? json({
              ...row.rate,
              accountId: id,
              asOf,
              expiresAt: asOf + 300000,
              state: 'quoted',
              unit: 'hour',
            })
          : missing()
      if (sandboxAccount) {
        const funding = await sandboxCredits.funding(id)
        const now = Date.now()
        return json({
          accountId: id, currency: 'AUD', revision: 'sandbox-' + funding.availableE8,
          asOf: now, expiresAt: now + 30000, state: 'verified',
          checkout: 'sandbox', ...funding,
        })
      }
      if (!row?.wallet) return missing()
      const prepaidE8 = (await creditLeftCents(await data.forAccount(id),id,asOf)) * 1_000_000
      const w = {...row.wallet,prepaidE8}
      if (billingSnapshot) {
        const snapshot = billingSnapshot(id)
        if (!snapshot || snapshot.account !== id) return missing()
        for (const field of ['prepaidE8', 'heldE8', 'settledNotPostedE8']) {
          if (!Number.isSafeInteger(snapshot[field]) || snapshot[field] < 0) return missing()
          w[field] = snapshot[field]
        }
        if (w.prepaidE8 < w.heldE8 + w.settledNotPostedE8) return missing()
      }
      return json({
        ...w,
        accountId: id,
        asOf,
        expiresAt: asOf + 30000,
        state: 'verified',
        availableE8: w.prepaidE8 - w.heldE8 - w.settledNotPostedE8,
      })
    }
    if (path.startsWith('/api/staff/') && !staff) return missing()
    const service = await provider(id ?? null, resource ?? path)
    return service ? json(service) : missing()
  }
  // One embedded Postgres session. Keep role changes and RESET together.
  let tail = Promise.resolve()
  return {
    pg,
    data,
    close: async () => {
      await lab?.close()
      await pg.close()
      await server.close()
    },
    read(url, mode = 'team', init) {
      const result = tail
        .then(() => read(url, mode, init))
        .catch((e) => {
          if (e.status) return json({ error: e.message }, { status: e.status })
          if(real)console.error('Lab request failed',e.name,e.code,e.stack?.split('\n').find(line=>line.includes('/worker/'))?.slice(-110))
          else console.error(e)
          return json({ error: 'Unavailable' }, { status: 503 })
        })
      tail = result.then(() => {})
      return result
    },
  }
}
