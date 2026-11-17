import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { ClawBackups } from '@/lib/console-api'

const now = Date.now()
const backups: ClawBackups[] = [
  {
    claw: 'acme',
    label: 'Acme assistant',
    state: 'on',
    every: '6 h',
    keeps: '30 days',
    points: [0, 1, 2].map((i) => ({
      id: `p${i}`,
      at: new Date(now - (2 + 6 * i) * 3600_000).toISOString(),
      kind: 'scheduled' as const,
    })),
  },
  {
    claw: 'ops',
    label: 'Acme ops',
    state: 'off',
    every: '6 h',
    keeps: '30 days',
    points: [],
  },
]

// The Worker: a write records the ask (202), a read answers the list.
type Sent = { url: string; method: string; body: unknown }
function worker(list: ClawBackups[] = backups) {
  const sent: Sent[] = []
  vi.spyOn(window, 'fetch').mockImplementation(async (input, init) => {
    const method = init?.method ?? 'GET'
    const body = init?.body ? JSON.parse(String(init.body)) : undefined
    if (method !== 'GET') sent.push({ url: String(input), method, body })
    const data =
      method === 'GET'
        ? list
        : { request: crypto.randomUUID(), state: 'queued' }
    return new Response(JSON.stringify(data), {
      status: method === 'GET' ? 200 : 202,
      headers: { 'content-type': 'application/json' },
    })
  })
  return sent
}
afterEach(() => {
  vi.restoreAllMocks()
})

describe('Backups page', () => {
  it('shows each claw, the newest backup first, and asks for no key', async () => {
    const s = await renderRoute('/backups', { backups })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    await expect.element(s.getByText('2 h ago')).toBeVisible()
    await expect.element(s.getByText('Older backups (2)')).toBeVisible()
    await expect
      .element(s.getByText('Deleted with the claw if the plan ends.').first())
      .toBeVisible()
    expect(document.body.textContent).not.toMatch(/passphrase|secret/i)
  })

  it('turns backups back on with one button, no plan check', async () => {
    const sent = worker()
    const s = await renderRoute('/backups', { backups })
    await expect.element(s.getByText('Turned off')).toBeVisible()
    await s.getByRole('button', { name: 'Turn on backups' }).click()
    await expect
      .element(s.getByText('Backups are on for Acme ops'))
      .toBeVisible()
    expect(sent).toEqual([
      { url: '/api/backups/ops', method: 'POST', body: { on: true } },
    ])
  })

  it('asks before it deletes all backups', async () => {
    const sent = worker()
    const s = await renderRoute('/backups', { backups })
    await s.getByRole('button', { name: 'More for Acme assistant' }).click()
    await s.getByRole('menuitem', { name: 'Delete all backups' }).click()
    await expect
      .element(s.getByText('This cannot be undone. Backups turn off.'))
      .toBeVisible()
    await s.getByRole('button', { name: 'Delete', exact: true }).click()
    await expect
      .poll(() => sent)
      .toEqual([{ url: '/api/backups/acme', method: 'DELETE', body: {} }])
  })

  it('restores only after the claw name is typed', async () => {
    const sent = worker()
    const s = await renderRoute('/backups', { backups })
    await s
      .getByRole('button', { name: /^Restore / })
      .first()
      .click()
    await expect
      .element(s.getByText(/A backup of the claw as it is/))
      .toBeVisible()
    const go = s.getByRole('button', { name: 'Restore', exact: true })
    await expect.element(go).toBeDisabled()
    await s.getByLabelText('Type Acme assistant to confirm').fill('Acme')
    await expect.element(go).toBeDisabled()
    await s
      .getByLabelText('Type Acme assistant to confirm')
      .fill('Acme assistant')
    await expect.element(go).toBeEnabled()
    await go.click()
    await expect
      .element(s.getByText('Restore of Acme assistant started'))
      .toBeVisible()
    // The Worker checks the typed name again.
    expect(sent).toEqual([
      {
        url: '/api/backups/acme/restore',
        method: 'POST',
        body: { point: 'p0', confirm: 'Acme assistant' },
      },
    ])
  })

  it('holds the buttons while a job runs on the claw', async () => {
    const busy = [{ ...backups[0], job: { kind: 'now', state: 'running' } }]
    const s = await renderRoute('/backups', { backups: busy })
    await expect.element(s.getByText('Backup running.')).toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Back up now' }))
      .toBeDisabled()
    await expect
      .element(s.getByRole('button', { name: /^Restore / }).first())
      .toBeDisabled()
  })

  it('exports, then shows a one-day download link', async () => {
    const sent = worker()
    const s = await renderRoute('/backups', { backups })
    await s.getByRole('button', { name: 'Export' }).first().click()
    await expect.poll(() => sent[0]?.url).toBe('/api/claws/acme/export')
    const ready = [
      {
        ...backups[0],
        export: { id: 'r1', state: 'done', at: new Date().toISOString() },
      },
    ]
    const t = await renderRoute('/backups', { backups: ready })
    await expect
      .element(t.getByRole('link', { name: 'Download' }))
      .toHaveAttribute('href', '/api/claws/acme/export/r1')
  })
})
