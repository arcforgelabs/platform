import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'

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
    const s = await renderRoute('/agents', {
      claws: [
        {
          name: 'c235hc',
          label: 'Team server',
          url: 'https://team.example.test',
        },
      ],
      backups: [
        {
          claw: 'c235hc',
          label: 'Team server',
          state: 'on',
          every: '6 h',
          keeps: '30 days',
          points: [],
        },
      ],
    })
    const more = s.getByRole('button', { name: 'More for Team server' })
    await expect.element(more).toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'Open Team server', exact: true }))
      .toBeInTheDocument()
    await expect
      .element(s.getByRole('button', { name: 'Support access', exact: true }))
      .not.toBeInTheDocument()
    await more.click()
    await s
      .getByRole('menuitem', { name: 'Support access', exact: true })
      .click()
    await expect
      .element(s.getByRole('dialog', { name: 'Support access — Team server' }))
      .toBeVisible()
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
    await userEvent.keyboard('{Escape}')
    await expect.element(more).toHaveFocus()
  })
})
