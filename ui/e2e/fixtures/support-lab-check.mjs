// Exercise the isolated local preview only. Never contact a provider.
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { existsSync } from 'node:fs'

const marker = 'BluePine' + randomUUID().slice(0, 5)
const continuity =
  process.argv.includes('--real') &&
  existsSync('/run/platform-lab-agent/draft.sock')

const real = process.argv.includes('--real')
const origin = real ? 'http://127.0.0.1:32886' : 'http://127.0.0.1:32885'
const created = []
const tickets = '/api/accounts/c7k2mq/tickets'
async function call(path, status, mode = 'team', payload) {
  const response = await fetch(origin + path, {
    redirect: 'error',
    method: payload ? 'POST' : 'GET',
    headers: {
      origin,
      cookie: 'mode=' + mode,
      'content-type': 'application/json',
    },
    body: payload ? JSON.stringify(payload) : undefined,
    signal: AbortSignal.timeout(125000),
  })
  assert.equal(
    response.status,
    status,
    path + ' expected ' + status + ' got ' + response.status
  )
  if (real && status === 201 && path.endsWith('/tickets')) {
    const { ticket } = await response.clone().json()
    assert.match(ticket.id, /^s[a-z0-9]{9}$/)
    created.push([path + '/' + ticket.id, mode])
  }
  return response
}
// The lab database survives restarts. Only close tickets created in this run,
// even if a model assertion fails. Retain their transcripts for inspection.
try {
  await verify()
} finally {
  const results = await Promise.allSettled(created.map(async ([path, mode]) => {
    const response = await fetch(origin + path, {
      method: 'PUT',
      redirect: 'error',
      headers: { origin, cookie: 'mode=' + mode, 'content-type': 'application/json' },
      body: JSON.stringify({ state: 'closed' }),
      signal: AbortSignal.timeout(15000),
    })
    assert.equal(response.status, 200, 'Close test ticket ' + path)
  }))
  for (const result of results) if (result.status === 'rejected') throw result.reason
}

async function verify() {
  assert.deepEqual(await (await call('/api/preview/support-lab', 200)).json(), {
    desk: real ? 'chatwoot-ce' : 'local-only',
    agent: 'support-lab',
  })
  await call('/', 200)
  const { ticket } = await (
    await call(tickets, 201, 'team', {
      requestId: randomUUID(),
      box: null,
      title: 'Pairing code',
      body: continuity
        ? 'I named my laptop ' +
          marker +
          '. What steps and example pairing code does the published Pairing code article give for this laptop?'
        : 'Which pairing code should I use?',
    })
  ).json()
  const path = '/api/staff/tickets/' + ticket.id + '/draft-note'
  await call(path, 404, 'team', {})
  let receipt
  if (real) {
    for (let i = 0; i < 75; i++) {
      const response = await fetch(origin + path, {
        headers: { cookie: 'mode=staff' },
        redirect: 'error',
      })
      if (response.ok) {
        receipt = { privateNote: (await response.json()).id }
        break
      }
      await new Promise((resolve) => setTimeout(resolve, 2000))
    }
    assert.ok(receipt, 'No automatic private draft from signed webhook')
  } else {
    await call(path, 404, 'staff')
    receipt = await (await call(path, 200, 'staff', {})).json()
  }
  const note = await (await call(path, 200, 'staff')).json()
  assert.equal(note.private, true)
  assert.equal(note.id, receipt.privateNote)
  assert.match(note.content, /devices/i)
  assert.match(note.content, /pair/i)
  assert.match(note.content, /LAB-765432/)
  assert.match(
    note.content,
    real
      ? /http:\/\/127\.0\.0\.1:32900\/hc\/lab\/articles\/pair$/
      : /https:\/\/desk.invalid\/hc\/lab\/articles\/pair$/
  )
  await call(path, 409, 'staff', {})
  await call(path, 404, 'team')
  const customer = await (await call(tickets + '/' + ticket.id, 200)).json()
  assert.equal(customer.messages.length, 1)
  assert.doesNotMatch(JSON.stringify(customer), /LAB-765432|desk\.invalid/)
  if (real) {
    const article = await fetch('http://127.0.0.1:32900/hc/lab/articles/pair', {
      redirect: 'error',
    })
    assert.equal(article.status, 200)
    assert.match(await article.text(), /LAB-765432/)
    const { readFileSync } = await import('node:fs')
    const { accountId, inboxId, token } = JSON.parse(
      readFileSync('/run/arc-support-lab/client.json', 'utf8')
    )
    assert.equal(accountId, note.account)
    assert.ok(Number.isSafeInteger(note.conversation) && note.conversation > 0)
    const endpoint =
      'http://127.0.0.1:32900/api/v1/accounts/' +
      accountId +
      '/conversations/' +
      note.conversation
    const headers = {
      Authorization: 'Bearer ' + token,
      'content-type': 'application/json',
    }
    const conversation = await (
      await fetch(endpoint, { headers, redirect: 'error' })
    ).json()
    assert.equal(conversation.inbox_id, inboxId)
    assert.equal(conversation.meta.channel, 'Channel::Api')
    assert.equal(conversation.meta.hmac_verified, true)
    const page = await (
      await fetch(endpoint + '/messages', { headers, redirect: 'error' })
    ).json()
    assert.equal(page.payload.filter((m) => m.private).length, 1)
    assert.equal(
      page.payload.filter((m) => !m.private && m.message_type === 1).length,
      0
    )
    console.log(
      'Platform ' + origin + '/support?account=c7k2mq&ticket=' + ticket.id
    )
  }
  if (real)
    console.log(
      'Chatwoot http://127.0.0.1:32900/app/accounts/' +
        note.account +
        '/conversations/' +
        note.conversation
    )
  console.log(
    'Verified local private note, staff access, duplicate suppression and customer history.',
    path
  )

  if (continuity) {
    async function nextNote(id, previous) {
      for (let attempt = 0; attempt < 75; attempt++) {
        const response = await fetch(
          origin + '/api/staff/tickets/' + id + '/draft-note',
          {
            headers: { cookie: 'mode=staff' },
            redirect: 'error',
          }
        )
        if (response.ok) {
          const result = await response.json()
          if (result.id !== previous && result.private) return result
        }
        await new Promise((resolve) => setTimeout(resolve, 2000))
      }
      assert.fail('Missing follow-up draft')
    }
    await call(tickets + '/' + ticket.id + '/messages', 201, 'team', {
      body: 'What exact laptop name did I give in my first message, and what example code is shown in the Pairing code article? Please include both.',
    })
    const follow = await nextNote(ticket.id, note.id)
    assert.equal(follow.conversation, note.conversation)
    assert.ok(follow.content.includes(marker))
    assert.match(follow.content, /LAB-765432/)
    const detail = await (await call(tickets + '/' + ticket.id, 200)).json()
    assert.equal(detail.messages.length, 2)
    assert.doesNotMatch(JSON.stringify(detail), /LAB-765432/)
    const seen = new Set([note.conversation])
    for (const [mode, account] of [
      ['member', 'c7k2mq'],
      ['team', 'c235hc'],
      ['team', 'c7k2mq'],
    ]) {
      const other = await (
        await call('/api/accounts/' + account + '/tickets', 201, mode, {
          requestId: randomUUID(),
          box: null,
          title: 'Device name',
          body: 'What was the exact laptop name I gave you earlier?',
        })
      ).json()
      const isolated = await nextNote(other.ticket.id)
      assert.ok(!seen.has(isolated.conversation))
      seen.add(isolated.conversation)
      assert.ok(!isolated.content.includes(marker))
    }
    console.log(
      'Verified follow-up recall and separate user, account and ticket drafts.'
    )
  }
}
