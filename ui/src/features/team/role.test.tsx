import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import type { Team } from '@/lib/console-api'

afterEach(() => vi.unstubAllGlobals())

const team = (role: 'owner' | 'admin'): Team => ({
  account: { id: 'c7k2mq', name: 'Acme', role },
  claws: [],
  seatsIncluded: null,
  members: [
    {
      uid: 'u1',
      email: 'kim@acme.example',
      name: 'Kim',
      role: 'owner',
      claws: [],
    },
    {
      uid: 'u2',
      email: 'lou@acme.example',
      name: 'Lou',
      role: 'member',
      claws: [],
    },
  ],
})

function worker(status: number, error?: string) {
  const writes: string[] = []
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
    if (init?.method) {
      writes.push(`${init.method} ${path} ${init.body}`)
      return new Response(JSON.stringify(error ? { error } : { ok: true }), {
        status,
      })
    }
    if (path === '/api/me')
      return new Response(JSON.stringify({ accounts: [team('owner').account] }))
    return new Response(
      JSON.stringify({
        role: 'owner',
        boxes: [],
        seatsIncluded: null,
        members: team('owner').members,
      })
    )
  })
  return writes
}

describe('Role change', () => {
  it('lets an Owner make a Member an Admin', async () => {
    const writes = worker(200)
    const s = await renderRoute('/team', { team: team('owner') })
    await userEvent.click(s.getByText('Lou', { exact: true }))
    await userEvent.selectOptions(s.getByLabelText('Role'), 'admin')
    await expect
      .poll(() => writes)
      .toEqual(['PUT /api/accounts/c7k2mq/members/u2/role {"role":"admin"}'])
  })

  it("shows the Worker's refusal for the last Owner", async () => {
    worker(409, 'an account keeps one Owner')
    const s = await renderRoute('/team', { team: team('owner') })
    await userEvent.click(s.getByText('Kim', { exact: true }))
    await userEvent.selectOptions(s.getByLabelText('Role'), 'member')
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('an account keeps one Owner')
  })

  it('shows an Admin no role control', async () => {
    worker(200)
    const s = await renderRoute('/team', { team: team('admin') })
    await userEvent.click(s.getByText('Lou', { exact: true }))
    await expect.element(s.getByLabelText('Role')).not.toBeInTheDocument()
  })
})
