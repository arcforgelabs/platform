import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'

afterEach(() => vi.unstubAllGlobals())

describe('agent ticket access', () => {
  it('shows the levels and saves a change for another agent', async () => {
    const writes: { path: string; body: unknown }[] = []
    const wire = {
      access: {
        own: 'write',
        for: 'none',
        boxes: {},
        anyBox: 'none',
        account: 'none',
      },
      boxes: [{ id: 'bops01', label: 'Ops' }],
    }
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push({ path, body: JSON.parse(String(init.body)) })
        return Response.json(wire)
      }
      if (path.endsWith('/ticket-access')) return Response.json(wire)
      return Response.json({})
    })
    const s = await renderRoute('/agents', {
      claws: [{ name: 'c235hc', label: 'Reef', url: 'https://r.example' }],
      backups: [
        {
          claw: 'c235hc',
          label: 'Reef',
          state: 'on',
          every: '6 h',
          keeps: '30 days',
          points: [],
        },
      ],
    })
    await s.getByRole('button', { name: 'More for Reef' }).click()
    await s.getByRole('menuitem', { name: 'Ticket access' }).click()
    await expect
      .element(s.getByLabelText('Tickets this agent opened'))
      .toHaveValue('write')
    await userEvent.selectOptions(s.getByLabelText('Tickets for Ops'), 'read')
    await userEvent.click(s.getByRole('button', { name: 'Save' }))
    await expect
      .poll(() => writes)
      .toEqual([
        {
          path: '/api/claws/c235hc/ticket-access',
          body: {
            own: 'write',
            for: 'none',
            boxes: { bops01: { opened: 'none', for: 'read' } },
            anyBox: 'none',
            account: 'none',
          },
        },
      ])
  })
})
