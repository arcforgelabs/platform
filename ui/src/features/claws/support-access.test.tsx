import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { userEvent } from 'vitest/browser'
import { SupportAccess } from './support-access'

afterEach(() => vi.unstubAllGlobals())

describe('support access controls', () => {
  it('sends the requested time and End now, without presenting a queued job as revoked SSH sessions', async () => {
    const writes: { method: string; body: unknown }[] = []
    vi.stubGlobal('fetch', async (_path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push({
          method: init.method,
          body: JSON.parse(String(init.body)),
        })
        return Response.json({ state: 'queued' }, { status: 202 })
      }
      return Response.json({
        grant: null,
        job: { state: 'queued' },
        events: [],
      })
    })
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    const s = await render(
      <QueryClientProvider client={client}>
        <SupportAccess box='c235hc' label='Team server' />
      </QueryClientProvider>
    )
    await userEvent.click(
      s.getByRole('button', { name: 'Support access', exact: true })
    )
    await expect
      .element(
        s.getByText(
          'Existing sessions and multiplexed connections can continue.',
          { exact: false }
        )
      )
      .toBeVisible()
    await userEvent.fill(
      s.getByLabelText('Allow support until (maximum 7 days)'),
      '2026-11-19T12:00'
    )
    await userEvent.fill(
      s.getByLabelText('Reason (no private details)'),
      'Investigate SSH'
    )
    await userEvent.click(
      s.getByRole('button', { name: 'Allow support until this time' })
    )
    await expect
      .poll(() => writes[0])
      .toEqual({
        method: 'PUT',
        body: {
          until: new Date('2026-11-19T12:00').toISOString(),
          reason: 'Investigate SSH',
        },
      })
    await userEvent.click(
      s.getByRole('button', { name: 'End support access now' })
    )
    await expect.poll(() => writes[1]?.method).toBe('DELETE')
    await expect
      .element(
        s.getByText('Host access is not independently verified.', {
          exact: false,
        })
      )
      .toBeVisible()
  })
})
