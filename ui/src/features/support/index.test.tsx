import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import type { Ticket } from '@/lib/support-api'

afterEach(() => vi.unstubAllGlobals())

const ticket = (over: Partial<Ticket>): Ticket => ({
  id: 'sa000000000',
  account: 'cqrs00',
  box: 'cqrs00',
  title: 'Agent stopped answering',
  state: 'waiting',
  openedBy: 'u1',
  openedName: 'jordan',
  source: 'console',
  created: '2026-11-24T00:00:00Z',
  updated: '2026-11-24T01:00:00Z',
  ...over,
})

const me = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
  accounts: [{ id: 'cqrs00', name: 'Quarry', role: 'member' }],
}

describe('Support page', () => {
  it('lists open tickets, keeps closed ones behind a tap, and searches', async () => {
    const paths: string[] = []
    vi.stubGlobal('fetch', async (path: string) => {
      paths.push(path)
      return Response.json({
        tickets: [
          ticket({}),
          ticket({
            id: 'sb000000000',
            title: 'Invoice email bounced',
            state: 'closed',
          }),
        ],
      })
    })
    const s = await renderRoute('/support', { me })
    await expect.element(s.getByText('Agent stopped answering')).toBeVisible()
    await expect.element(s.getByText('Your reply')).toBeVisible()
    await expect
      .element(s.getByText('Invoice email bounced'))
      .not.toBeInTheDocument()
    await userEvent.click(s.getByRole('button', { name: 'Closed (1)' }))
    await expect.element(s.getByText('Invoice email bounced')).toBeVisible()
    await s.getByRole('searchbox').fill('invoice')
    await expect
      .element(s.getByText('Agent stopped answering'))
      .not.toBeInTheDocument()
    expect(paths).toEqual(['/api/accounts/cqrs00/tickets'])
  })

  it('opens a ticket, shows the replies and sends a reply', async () => {
    const writes: { method: string; path: string; body: unknown }[] = []
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push({
          method: init.method,
          path,
          body: JSON.parse(String(init.body)),
        })
        return Response.json({ ok: true }, { status: 201 })
      }
      if (path.endsWith('/tickets/sa000000000'))
        return Response.json({
          ticket: ticket({}),
          messages: [
            {
              id: 1,
              author: 'jordan',
              kind: 'customer',
              body: 'It does not reply.',
              at: '2026-11-24T00:00:00Z',
            },
            {
              id: 2,
              author: 'sam',
              kind: 'staff',
              body: 'Try now please.',
              at: '2026-11-24T01:00:00Z',
            },
          ],
        })
      return Response.json({ tickets: [ticket({})] })
    })
    const s = await renderRoute('/support', { me })
    await userEvent.click(s.getByText('Agent stopped answering'))
    await expect.element(s.getByText('Try now please.')).toBeVisible()
    await expect.element(s.getByText(/Arc Forge support · sam/)).toBeVisible()
    await userEvent.fill(s.getByLabelText('Reply'), 'Works now, thanks')
    await userEvent.click(s.getByRole('button', { name: 'Send', exact: true }))
    await expect
      .poll(() => writes)
      .toEqual([
        {
          method: 'POST',
          path: '/api/accounts/cqrs00/tickets/sa000000000/messages',
          body: { body: 'Works now, thanks' },
        },
      ])
  })

  it('sends a new request for the account', async () => {
    const writes: { path: string; body: unknown }[] = []
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push({ path, body: JSON.parse(String(init.body)) })
        return Response.json({ ticket: ticket({}) }, { status: 201 })
      }
      return Response.json({ tickets: [] })
    })
    const s = await renderRoute('/support', {
      me,
      claws: [{ name: 'cqrs00', label: 'Quarry agent', url: 'https://q' }],
    })
    await userEvent.click(
      s.getByRole('button', { name: 'New request', exact: true })
    )
    const send = s.getByRole('button', { name: 'Send request' })
    await expect.element(send).toBeDisabled()
    await userEvent.fill(s.getByLabelText('Short title'), 'Slow replies')
    await userEvent.fill(
      s.getByLabelText('What went wrong?'),
      'It takes a minute.'
    )
    await userEvent.selectOptions(s.getByLabelText('Agent'), 'cqrs00')
    await userEvent.click(send)
    await expect
      .poll(() => writes)
      .toEqual([
        {
          path: '/api/accounts/cqrs00/tickets',
          body: {
            title: 'Slow replies',
            body: 'It takes a minute.',
            box: 'cqrs00',
          },
        },
      ])
  })
})
