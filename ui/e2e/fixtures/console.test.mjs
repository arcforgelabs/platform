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
    studio = '/api/accounts/c235hc/'
  const sessions =
    'session-activity?from=' + (Date.now() - 86400000) + '&until=' + Date.now()
  assert.equal((await read(north + sessions)).total, 2)
  assert.equal((await read(north + sessions + '&person=member')).total, 0)
  assert.equal((await read(studio + sessions)).total, 0)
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
        'select contact_last_seen_at from chatwoot.conversations'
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
        'select contact_last_seen_at from chatwoot.conversations'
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
  assert.equal((await get(studio + 'billing/statement')).status, 404)
  const month = await read(north + 'billing/usage?range=30')
  assert.equal(month.days.length, 30)
  assert.equal(month.days[0].computersMinor, null)
  assert.equal(month.days[0].backupsMinor, 9)
  assert.equal((await read(north + 'billing/usage?range=7')).days.length, 7)
  assert.equal(
    (await read(north + 'billing/usage?range=7')).days.at(-1).tokensMinor,
    25
  )
  assert.equal((await get(north + 'billing/usage?range=15')).status, 400)
  assert.equal((await read('/api/backups')).length, 2)
  assert.equal((await read('/api/claws/bbc123/support')).events.length, 1)
  await app.pg.exec(
    "update fixture.agent set label='Renamed' where id='bbc123'; update console.support_tickets set title='Updated ticket' where id='sa00000000'; update fixture.funding set wallet=jsonb_set(wallet,'{prepaidE8}','6000000000') where account='c7k2mq'"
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
  assert.deepEqual((await read(studio + 'systems')).computers, [])
})
