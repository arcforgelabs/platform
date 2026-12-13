import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { userEvent } from 'vitest/browser'
import { StaffTickets } from './tickets'

afterEach(() => vi.unstubAllGlobals())

const ticket = {
  id: 'sa000000000',
  account: 'c7k2mq',
  box: 'b4x9tz',
  title: 'Agent stopped answering',
  state: 'open',
  openedBy: 'u1',
  openedName: 'pat',
  source: 'agent',
  created: '2026-11-24T00:00:00Z',
  updated: '2026-11-24T01:00:00Z',
}

describe('Staff support tickets', () => {
  it('lists tickets that need us and answers one, closing it', async () => {
    const seen: string[] = []
    const writes: { path: string; body: unknown }[] = []
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push({ path, body: JSON.parse(String(init.body)) })
        return Response.json({ ok: true }, { status: 201 })
      }
      if (path.startsWith('/api/staff/tickets')) seen.push(path)
      if (path === '/api/staff/tickets/sa000000000')
        return Response.json({
          ticket,
          messages: [
            {
              id: 1,
              author: 'Reef',
              kind: 'agent',
              originBox: 'b4x9tz',
              body: 'WhatsApp link dropped.',
              at: '2026-11-24T00:00:00Z',
            },
          ],
        })
      if (path.startsWith('/api/staff/tickets'))
        return Response.json({ tickets: [ticket] })
      return Response.json({ adoptions: [] })
    })
    const s = await render(
      <QueryClientProvider client={new QueryClient()}>
        <StaffTickets />
      </QueryClientProvider>
    )
    await userEvent.click(s.getByText('Agent stopped answering'))
    await expect.element(s.getByText('WhatsApp link dropped.')).toBeVisible()
    await expect.element(s.getByText('Sent by OpenClaw')).toBeVisible()
    await expect.element(s.getByText(/Reef · Box b4x9tz/)).toBeVisible()
    await userEvent.fill(s.getByLabelText('Reply'), 'Fixed the link.')
    await userEvent.click(s.getByRole('button', { name: 'Send and close' }))
    await expect
      .poll(() => writes)
      .toEqual([
        {
          path: '/api/staff/tickets/sa000000000/messages',
          body: { body: 'Fixed the link.', state: 'closed' },
        },
      ])
    expect(seen[0]).toBe('/api/staff/tickets?state=open')
  })
})
