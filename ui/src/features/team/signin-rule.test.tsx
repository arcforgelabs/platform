import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import type { Team } from '@/lib/console-api'

afterEach(() => vi.unstubAllGlobals())

const team = (role: 'owner' | 'admin' | 'member'): Team => ({
  account: { id: 'c7k2mq', name: 'Acme', role },
  claws: [],
  seatsIncluded: null,
  signinRule: 'none',
  members: [
    {
      uid: 'u1',
      email: 'kim@acme.example',
      name: 'Kim',
      role: 'owner',
      claws: [],
    },
  ],
})

function worker(role: 'owner' | 'admin' | 'member', status = 200) {
  const writes: string[] = []
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
    if (init?.method) {
      writes.push(`${init.method} ${path} ${init.body}`)
      return new Response(
        JSON.stringify(status === 200 ? { ok: true } : { error: 'forbidden' }),
        { status }
      )
    }
    if (path === '/api/me')
      return new Response(JSON.stringify({ accounts: [team(role).account] }))
    return new Response(
      JSON.stringify({
        role,
        boxes: [],
        seatsIncluded: null,
        signinRule: 'none',
        members: team(role).members,
      })
    )
  })
  return writes
}

describe('Sign-in rule', () => {
  it('lets the Owner ask every person for a security key', async () => {
    const writes = worker('owner')
    const s = await renderRoute('/team', { team: team('owner') })
    await userEvent.click(
      s.getByLabelText('Security key required', { exact: false })
    )
    await expect
      .poll(() => writes)
      .toEqual(['PUT /api/accounts/c7k2mq/signin-rule {"rule":"security-key"}'])
  })

  it('shows an Admin the rule, with no choice', async () => {
    worker('admin')
    const s = await renderRoute('/team', { team: team('admin') })
    await expect
      .element(s.getByText('Optional.', { exact: false }))
      .toBeVisible()
    expect(s.getByRole('radio').elements()).toHaveLength(0)
  })
})
