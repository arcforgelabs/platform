import {readFileSync} from 'node:fs'
import {randomUUID} from 'node:crypto'
import assert from 'node:assert/strict'
import test from 'node:test'
import { openConsole } from './console.mjs'

test('Local console follows Postgres records, account policies and Worker reads', async (t) => {
  const app = await openConsole()
  t.after(() => app.close())
  const get = (path, mode) => app.read(new URL(path, 'http://localhost'), mode)
  const read = async (path) => {
    const res = await get(path)
    assert.equal(res.status, 200, path)
    return res.json()
  }
  const north = '/api/accounts/c7k2mq/',
    studio = '/api/accounts/c2t2pv/'
  const inventory = await read(north+'agents?view=customize')
  assert.equal(inventory.machines.length,2)
  assert.deepEqual(inventory.agents.filter(a=>a.gatewayId==='bef456').map(a=>a.label),['Luna','Nova'])
  assert.deepEqual((await read(north+'team')).boxes.map(b=>b.id).sort(),['bbc123','bef456'])
  const memberInventory=await (await get(north+'agents?view=customize','member')).json()
  assert.deepEqual(memberInventory.agents.map(a=>a.label),['Scout'])
  const nova='customize?agentId=bnv789&computerId=bef456&gatewayId=bef456&generation=1&upstreamAgentId=bnv789'
  assert.equal((await read(north+nova)).plugins.data[0].id,'Google Drive')
  assert.equal((await get(north+nova.replace('gatewayId=bef456','gatewayId=bbc123'))).status,404)
  const agentView = 'customize?agentId=bbc123&computerId=bbc123&gatewayId=bbc123&generation=1&upstreamAgentId=main'
  assert.equal((await read(north+agentView)).plugins.data[0].id,'GitHub')
  assert.equal((await get(studio+agentView)).status,404)
  assert.equal((await get(north+agentView.replace('agentId=bbc123','agentId=bef456'))).status,404)
  const post = (path, body) => app.read(new URL(north + path,'http://localhost'),'team',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)})
  const luna=nova.replace('agentId=bnv789','agentId=bef456').replace('upstreamAgentId=bnv789','upstreamAgentId=main')
  const shared={agent:'bnv789',gateway:'bef456',kind:'plugin',ref:'GitHub',on:true}
  const change=patch=>post('customize',{...shared,...patch})
  assert.equal((await change({gateway:'bbc123'})).status,404)
  assert.equal((await change({ref:'unknown-tool'})).status,404)
  assert.equal((await change({})).status,200)
  assert.ok((await read(north+luna)).plugins.data.some(item=>item.id==='GitHub'))
  assert.equal((await change({kind:'access',on:false})).status,200)
  assert.deepEqual((await read(north+nova)).localTools.blocked,['GitHub'])
  assert.deepEqual((await read(north+luna)).localTools.blocked,[])
  assert.equal((await change({kind:'access'})).status,200)
  assert.equal((await change({on:false})).status,200)
  assert.equal((await change({kind:'skill',ref:'Meeting notes'})).status,200)
  assert.ok(!(await read(north+luna)).skills.data.some(item=>item.id==='Meeting notes'))
  assert.equal((await change({kind:'skill',ref:'Meeting notes',on:false})).status,200)
  const technicalRequest = {box:'bnv789', title:'Technical', body:'Shared gateway test', requestId:'local-nova-ticket-001'}
  const technical = await post('tickets', technicalRequest)
  assert.equal(technical.status,201)
  const novaTicket = (await technical.json()).ticket
  const novaThread = await read(north+'tickets/'+novaTicket.id)
  assert.equal(novaThread.ticket.box,'bef456')
  assert.equal(novaThread.messages[0].body,'Shared gateway test')
  const inbox = async ticket => (await app.pg.query(`SELECT c.additional_attributes AS attrs,m.content
    FROM chatwoot.conversations c JOIN chatwoot.messages m ON m.conversation_id=c.display_id
    WHERE c.ticket_id=$1 ORDER BY m.id`,[ticket])).rows
  const replay = await post('tickets',technicalRequest)
  assert.equal(replay.status,200)
  assert.equal((await replay.json()).ticket.id,novaTicket.id)
  const novaMessages = await inbox(novaTicket.id)
  assert.equal(novaMessages.length,1)
  const [novaMessage] = novaMessages
  assert.equal(novaMessage.content,'Shared gateway test')
  assert.equal(novaMessage.attrs.arcforge_agent_name,'Nova')
  assert.equal(novaMessage.attrs.arcforge_agent_id,'bnv789')
  assert.equal(novaMessage.attrs.arcforge_ticket_title,'Technical')
  assert.equal((await get(studio+'tickets/'+novaTicket.id)).status,404)
  const general = await post('tickets',{box:null,title:'General',body:'General question'})
  assert.equal(general.status,201)
  const [generalMessage] = await inbox((await general.json()).ticket.id)
  assert.equal(generalMessage.content,'General question')
  assert.equal(generalMessage.attrs.arcforge_agent_id,undefined)
  assert.equal(generalMessage.attrs.arcforge_agent_name,undefined)
  const created=await post('tickets',{box:'bbc123',title:'Billing',body:'Can you explain this invoice?'})
  assert.equal(created.status,201)
  const conversation='tickets/'+(await created.json()).ticket.id
  assert.equal((await post(conversation+'/messages',{body:'More context'})).status,201)
  assert.equal((await read(north+conversation)).messages.length,2)
  const scoutMessages = await inbox(conversation.split('/')[1])
  assert.equal(scoutMessages.length,2)
  assert.equal(scoutMessages[1].attrs.arcforge_agent_name,'Scout')
  assert.equal(scoutMessages[1].attrs.arcforge_agent_id,'bbc123')
  assert.equal(scoutMessages[1].content,'More context')
  assert.equal((await get(studio+conversation)).status,404)
  const rename = (prefix, title) => app.read(new URL(prefix+conversation,'http://localhost'),'team',{
    method:'PUT', headers:{'content-type':'application/json'},body:JSON.stringify({title,expectedTitle:'Billing'})
  })
  assert.equal((await rename(studio,'Other')).status,404)
  assert.equal((await rename(north,'  ')).status,400)
  assert.equal((await rename(north,'Invoice question')).status,200)
  assert.equal((await rename(north,'Stale')).status,409)
  assert.equal((await read(north+conversation)).ticket.title,'Invoice question')
  // End and reopen send the same fields as the console, checked by the Worker.
  const setState = (prefix, body) => app.read(new URL(prefix+conversation,'http://localhost'),'team',{
    method:'PUT', headers:{'content-type':'application/json'},body:JSON.stringify(body)
  })
  for (const state of ['closed','open']) {
    const expectedUpdated = (await read(north+conversation)).ticket.updated
    assert.equal((await setState(studio,{state,expectedUpdated})).status,404)
    assert.equal((await setState(north,{state,expectedUpdated:'stale'})).status,409)
    assert.equal((await setState(north,{state,expectedUpdated})).status,200)
    assert.equal((await read(north+conversation)).ticket.state,state)
  }
  assert.equal((await setState(north,{state:'waiting'})).status,400)
  const sessions =
    'session-activity?from=' + (Date.now() - 86400000) + '&until=' + Date.now()
  assert.equal((await read(north + sessions)).total, 2)
  assert.equal((await read(north + sessions + '&person=member')).total, 0)
  assert.equal((await read(studio + sessions)).total, 0)
  const feed=await read(north+sessions)
  assert.deepEqual(feed.online.map(m=>m.uid),['owner'])
  assert.deepEqual((await read(studio+sessions)).online,[])
  assert.ok(feed.sessions.every(r=>r.title && r.preview))
  await app.pg.exec("update fixture.session set title='Updated title',preview='Updated preview' where agent='bbc123';update fixture.presence set online_until=now() where uid='owner'")
  const changed=await read(north+sessions)
  assert.deepEqual(changed.online,[])
  assert.ok(changed.sessions.some(r=>r.title==='Updated title' && r.preview==='Updated preview'))
  const profile =
    'session-activity?person=owner&from=' +
    (Date.now() - 30 * 86400000) +
    '&until=' +
    Date.now()
  const monthActivity = await read(north + profile)
  assert.ok(monthActivity.total > 2)
  assert.ok(monthActivity.sessions.every((row) => row.memberId === 'owner'))
  assert.equal(
    Object.values(monthActivity.counts).reduce((a, b) => a + b, 0),
    monthActivity.total
  )
  assert.equal((await read(studio + profile)).total, 0)
  for (const resource of [
    'team',
    'systems',
    'activity',
    'tickets',
    'boxes',
    'spend',
    'preferences',
  ]) {
    const result = await read(studio + resource)
    assert.doesNotMatch(
      JSON.stringify(result),
      /Scout|Luna|Alex Chen|North Shore|bbc123|bef456|c7k2mq/
    )
    assert.equal((await get(studio + resource, 'solo')).status, 404)
  }
  const latest = (await read(north + 'tickets')).tickets.find(
    (t) => t.id === 'sa00000000'
  ).latest
  const last = (await read(north + 'tickets/sa00000000')).messages.at(-1)
  assert.deepEqual(latest, {
    id: last.id,
    kind: last.kind,
    body: last.body.slice(0, 160),
  })
  const receipt = (prefix, unread, messageId = last.id) =>
    app.read(
      new URL(prefix + 'tickets/sa00000000/read', 'http://localhost'),
      'team',
      {
        method: 'PUT',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ messageId, unread }),
      }
    )
  const position = async () =>
    (await read(north + 'tickets/sa00000000')).ticket.receipt
  assert.equal((await receipt(studio, false)).status, 404)
  assert.equal((await receipt(north, false, last.id - 1)).status, 409)
  assert.equal(await position(), null)
  assert.equal((await receipt(north, false)).status, 200)
  assert.ok(
    (
      await app.pg.query(
        'select contact_last_seen_at from chatwoot.conversations where display_id=51'
      )
    ).rows[0].contact_last_seen_at
  )
  await app.pg.exec('delete from console.support_read_positions')
  assert.deepEqual(await position(), { messageId: last.id, unread: false })
  assert.equal((await receipt(north, true)).status, 200)
  assert.deepEqual(await position(), { messageId: last.id, unread: true })
  // Replies originating in Platform have a delivery id instead of an imported id.
  await app.pg.query(
    "insert into console.support_chatwoot_delivery(message_id,source_id,remote_message_id) select id,'test-origin',chatwoot_message_id from console.support_messages where id=$1",
    [last.id]
  )
  await app.pg.query(
    'update console.support_messages set chatwoot_message_id=null where id=$1',
    [last.id]
  )
  await app.pg.exec(
    'update chatwoot.conversations set contact_last_seen_at=null'
  )
  assert.equal((await receipt(north, false)).status, 200)
  assert.ok(
    (
      await app.pg.query(
        'select contact_last_seen_at from chatwoot.conversations where display_id=51'
      )
    ).rows[0].contact_last_seen_at
  )
  await app.pg.exec('delete from console.support_read_positions')
  assert.deepEqual(await position(), { messageId: last.id, unread: false })
  assert.equal((await get(studio + 'tickets/sa00000000')).status, 404)
  assert.equal((await get(north + 'billing/usage', 'member')).status, 403)
  assert.equal((await get(north + 'billing/funding', 'member')).status, 404)
  assert.equal((await get(studio + 'billing/funding')).status, 404)
  const statement = await read(north + 'billing/statement')
  assert.equal(statement.state, 'observed')
  assert.equal(statement.invoices[0].reference, 'INV-1001')
  assert.equal(statement.profile.card.last4, '4242')
  assert.equal(statement.profile.canUpdate,true)
  assert.equal('previewCard' in statement.profile,false)
  assert.deepEqual(await (await post('billing/portal', {})).json(),{url:north+'billing/preview-card'})
  assert.equal((await post('billing/preview-card', {number:'invalid'})).status,404)
  assert.equal((await post('billing/preview-card', {})).status,200)
  assert.equal((await read(north+'billing/statement')).profile.card.last4,'4444')
  assert.equal((await get(studio + 'billing/statement')).status, 404)
  const month = await read(north + 'billing/usage?range=30')
  assert.equal(month.days.length, 30)
  const hours=month.days.flatMap(d=>d.meters.filter(m=>m.meter==='vultr_hour'))
  assert.equal(hours.reduce((sum,m)=>sum+m.quantity,0),144)
  assert.ok(hours.every(m=>m.quantity>0 && m.quantity<=24))
  for (const day of month.days) {
    assert.ok(Math.abs(day.meters.reduce((sum,m)=>sum+m.cost,0)-(day.computersMinor??0)-day.backupsMinor)<1e-9)
  }
  assert.equal(month.days.at(-1).meters.find(m=>m.meter==='r2_gb_month').quantity,4)
  assert.equal(month.days.at(-1).tokenUnits, 30000)
  assert.equal(month.days[0].computersMinor, null)
  // Change the contract event alone. The usage response must follow the
  // precise debit, without using the raw provider estimate or another payer.
  await app.pg.exec('create temporary table saved_usage as select * from fixture.usage_event')
  try {
    await app.pg.exec(`update fixture.usage_event set event=jsonb_set(event,'{properties,amount_aud_1e8}','"15000"') where meter='tokens'`)
    const changed = await read(north+'billing/usage?range=7')
    assert.equal(changed.days.at(-1).tokensMinor,0.015)
    assert.equal(changed.days.at(-1).tokenUnits,30000)
    assert.ok((await read(north+'billing/statement')).prepaidAudMinor>statement.prepaidAudMinor)
    assert.ok((await read(north+'billing/funding')).availableE8>4750000000)
    assert.doesNotMatch(JSON.stringify(changed),/local-customer|local-contract|transaction_id/)
    await app.pg.exec("update fixture.usage_event set contract='other' where meter='tokens'")
    assert.equal((await read(north+'billing/usage?range=7')).days.at(-1).tokensMinor,null)
  } finally { await app.pg.exec('delete from fixture.usage_event; insert into fixture.usage_event select * from saved_usage; drop table saved_usage') }
  assert.equal(month.days[0].backupsMinor, 9.9)
  assert.equal((await read(north + 'billing/usage?range=7')).days.length, 7)
  assert.equal(
    (await read(north + 'billing/usage?range=7')).days.at(-1).tokensMinor,
    25
  )
  assert.equal((await get(north + 'billing/usage?range=15')).status, 400)
  assert.equal((await read('/api/backups')).length, 2)
  assert.equal((await read('/api/claws/bbc123/support')).events.length, 1)
  await app.pg.exec(
    "update fixture.agent set label='Renamed' where id='bbc123'; update console.support_tickets set title='Updated ticket' where id='sa00000000'; update console.credit_topups set commit_cents=commit_cents+1000,price_cents=price_cents+1100 where account_id='c7k2mq'"
  )
  for (const path of [
    '/api/me/claws',
    '/api/backups',
    north + 'team',
    north + 'systems',
    north + 'boxes',
  ])
    assert.match(JSON.stringify(await read(path)), /Renamed/)
  assert.equal(
    (await read(north + 'tickets/sa00000000')).ticket.title,
    'Updated ticket'
  )
  assert.equal((await read(north + 'billing/funding')).availableE8, 5750000000)
  assert.equal((await read(north + 'billing/statement')).prepaidAudMinor,6000)
  assert.deepEqual((await read(studio + 'systems')).computers, [])
  const png='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='
  const payload={body:'Screen capture',requestId:'local-image-test-001',image:'data:image/png;base64,'+png}
  const endpoint='tickets/sa00000000/messages'
  assert.equal((await post(endpoint,{...payload,image:'data:image/png;base64,AAAA'})).status,400)
  const sent=await post(endpoint,payload)
  assert.equal(sent.status,201)
  const imagePath=endpoint+'/'+(await sent.json()).messageId+'/image'
  const image=await get(north+imagePath)
  assert.equal(image.headers.get('content-type'),'image/png')
  assert.equal(Buffer.from(await image.arrayBuffer()).toString('base64'),png)
  assert.equal((await get(studio+imagePath)).status,404)
  assert.equal((await post(endpoint,payload)).status,201)
  const files=await app.pg.query("SELECT attachment FROM chatwoot.messages WHERE conversation_id=51 AND mime='image/png' AND content='Screen capture'")
  assert.equal((await post(conversation+'/messages',payload)).status,201)
  const extra=await app.pg.query("SELECT attachment FROM chatwoot.messages WHERE conversation_id<>51 AND mime='image/png'")
  assert.equal(extra.rows.length,1)
  assert.equal(files.rows.length,1)
  assert.equal(Buffer.from(files.rows[0].attachment).toString('base64'),png)
})

test('template creation pins the catalog release and scopes inventory to the owner',async t=>{
 const app=await openConsole()
 t.after(()=>app.close())
 const rows=JSON.parse(readFileSync(new URL('./catalog.json',import.meta.url),'utf8'))
 const row=rows.find(r=>r.path.includes('templates?id=')&&r.path.includes('sdr&'))
 const data=Buffer.from(row.data,'base64')
 const {template}=JSON.parse(data)
 await app.pg.query('insert into fixture.catalog(path,mime,data) values ($1,$2,$3)',[row.path,row.mime,data])
 const body={name:'Test agent',avatar:template.icon??'',template:template.id,version:template.version,requestId:randomUUID()}
 const url=path=>new URL('/api/accounts/c7k2mq/'+path,'http://localhost')
 const create=(fields={},mode='team')=>app.read(url('template-agents'),mode,{method:'POST',body:JSON.stringify({...body,...fields})})
 assert.equal((await create({},'member')).status,404)
 assert.equal((await create({version:'invalid'})).status,404)
 const {agent}=await (await create()).json()
 assert.ok(agent)
 assert.equal((await (await create()).json()).agent,agent)
 await app.pg.exec('delete from fixture.catalog')
 const target=url('customize?agentId='+agent+'&computerId='+agent+'&gatewayId='+agent+'&generation=1&upstreamAgentId=main')
 const view=await (await app.read(target)).json()
 assert.equal(view.appliedTemplate.soul,template.soul)
 assert.deepEqual(view.appliedTemplate.dependencies,template.dependencies)
 for(const kind of ['plugin','skill'])assert.deepEqual(view[kind+'s'].data.map(d=>d.id),template.dependencies.filter(d=>d.kind===kind).map(d=>d.ref))
 assert.equal((await app.read(target,'member')).status,404)
 target.pathname=target.pathname.replace('c7k2mq','c2t2pv')
 assert.equal((await app.read(target)).status,404)
})

test('Sandbox checkout uses the Owner route and never mixes in demo funds', async (t) => {
  const { sandboxCredits } = await import('./sandbox-credits.mjs')
  const calls = []
  const sku = 'credits-face-50'
  const pack = { sku, label: 'Test credits', price_cents: 5000 }
  let cents = 0
  const port = sandboxCredits(async (path, input) => {
    calls.push({ path, input })
    if (path === '/bindings') return { studio:true, receiptPages:true }
    if (path.startsWith('/studio/receipts?')) return [{id:'studio-turn',at:new Date().toISOString(),tokens:3220,sent:1,amount_e8:62686}]
    if (path === '/studio/balance') return {balanceE8:99937314,heldE8:100,settledNotPostedE8:200}
    if (path === '/packs') return { packs: [pack] }
    if (path === '/topups') return { topup_id: randomUUID(), url: 'https://checkout.stripe.com/test' }
    if (path.startsWith('/receipts?')) return [{id:'scout-sample',at:new Date().toISOString(),tokens:2043,sent:1,amount_e8:36548}]
    if (path === '/balance') return { balanceE8: cents * 1e6 }
    if (path === '/statement') return {
      balanceE8: cents * 1e6,
      invoices: cents ? [{ reference: 'TEST-1', issuedAt: 1725000000000, amountPaidMinor: 5500 }] : [],
    }
    assert.fail(path)
  })
  const app = await openConsole(undefined, null, false, false, undefined, false, port)
  t.after(() => app.close())
  const route = (mode, body, account='c7k2mq', path='topups') =>
    app.read(new URL('/api/accounts/' + account + '/' + path, 'http://localhost'), mode,
      body ? { method: 'POST', headers: {'content-type':'application/json'}, body: JSON.stringify(body) } : undefined)
  assert.equal((await route('team', {sku}, 'c2t2pv')).status, 404)
  assert.equal((await route('member', {sku})).status, 403)
  assert.equal((await route('team', {sku, uid:'other'})).status, 400)
  const statement = (mode='team') => route(mode, null, 'c7k2mq', 'billing/statement')
  assert.equal((await statement('member')).status, 403)
  assert.equal((await route('team', {}, 'c7k2mq', 'billing/portal')).status, 404)
  assert.deepEqual(calls.map(x=>x.path), ['/bindings'])
  const studioUsage = await (await route('team',null,'c2t2pv','billing/usage')).json()
  assert.equal(studioUsage.days[0].tokenUnits,3220)
  assert.equal((await (await route('team',null,'c2t2pv','billing/funding')).json()).availableE8,99937014)
  assert.equal((await route('member',null,'c2t2pv','billing/usage')).status,404)
  const before = await (await statement()).json()
  assert.equal(before.sandbox, true)
  assert.equal(before.profile, null)
  assert.equal(before.prepaidAudMinor, 0)
  assert.deepEqual(before.invoices, [])
  assert.deepEqual(await (await route('team')).json(), { packs: [pack] })
  const balance = async () => (await route('team', null, 'c7k2mq', 'billing/funding')).json()
  const usage = await (await route('team', null, 'c7k2mq', 'billing/usage')).json()
  assert.equal(usage.days[0].tokenUnits,2043)
  assert.equal(usage.days[0].tokensMinor,0.036548)
  const empty = await balance()
  assert.equal(empty.checkout, 'sandbox')
  assert.equal(empty.availableE8, 0)
  assert.equal(empty.purchaseOptions, undefined)
  assert.equal((await route('team', {sku})).status, 201)
  assert.deepEqual(calls.at(-1), {path:'/topups', input:{sku, uid:'owner', accountId:'c7k2mq'}})
  assert.equal((await balance()).availableE8, 0)
  cents = 5000
  assert.equal((await balance()).availableE8, 5000000000)
  const after = await (await statement()).json()
  assert.equal(after.prepaidAudMinor, 5000)
  assert.equal(after.latestInvoicesPaidMinor, 5500)
  assert.equal(after.invoices.length, 1)
  assert.equal(after.invoices[0].reference, 'TEST-1')
  assert.equal(after.invoices[0].paidMinor, 5500)
  cents = -1
  await assert.rejects(port.funding('c7k2mq'), /Invalid sandbox balance/)
})
