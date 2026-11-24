import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { demoTeam } from '@/lib/demo-data'

afterEach(() => vi.unstubAllGlobals())

describe('Team page', () => {
  it('counts seats, finds a person and shows agent access on a tap', async () => {
    const s = await renderRoute('/team', { team: demoTeam })
    await expect.element(s.getByText('4 of 10 seats used.')).toBeVisible()

    await s.getByRole('searchbox').fill('priya')
    await expect.element(s.getByText('Sam Ortiz')).not.toBeInTheDocument()
    await s.getByRole('searchbox').fill('')

    // No role opens an agent by itself: the Owner's switch works like anyone's.
    await userEvent.click(s.getByText('Jordan Lee'))
    const owner = s.getByRole('switch', {
      name: 'Jordan Lee can open Acme ops',
    })
    await expect.element(owner).toBeChecked()
    await expect.element(owner).toBeEnabled()

    await userEvent.click(s.getByText('Sam Ortiz'))
    const sam = s.getByRole('switch', { name: 'Sam Ortiz can open Acme ops' })
    await expect.element(sam).not.toBeChecked()
    await userEvent.click(sam)
    await expect.element(sam).toBeChecked()
  })

  it('reads the live team of the first account on /api/me', async () => {
    const seen: string[] = []
    vi.stubGlobal('fetch', async (path: string) => {
      seen.push(path)
      const body =
        path === '/api/me'
          ? { accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'admin' }] }
          : {
              role: 'admin',
              boxes: [{ id: 'b7k2mq', label: 'Sales box' }],
              seatsIncluded: null,
              members: [
                {
                  uid: 'u1',
                  email: 'kim@acme.example',
                  name: 'Kim',
                  role: 'owner',
                  boxes: [],
                },
                {
                  uid: 'u2',
                  email: 'lou@acme.example',
                  name: 'Lou',
                  role: 'member',
                  boxes: ['b7k2mq'],
                },
                {
                  uid: null,
                  inviteId: 'i1',
                  email: 'new@acme.example',
                  name: 'new@acme.example',
                  role: 'member',
                  boxes: [],
                  invited: true,
                },
              ],
            }
      return new Response(JSON.stringify(body), { status: 200 })
    })
    const s = await renderRoute('/team', {})
    await expect.element(s.getByText('3 people.')).toBeVisible()
    expect(seen).toContain('/api/accounts/c7k2mq/team')
    await userEvent.click(s.getByText('Lou', { exact: true }))
    await expect
      .element(s.getByRole('switch', { name: 'Lou can open Sales box' }))
      .toBeChecked()
    await expect.element(s.getByText('Invited')).toBeVisible()
  })

  it('hides and blocks an agent for a User, and an Owner gets no Block button', async () => {
    const writes: string[] = []
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push(`${init.method} ${path}`)
        return new Response(JSON.stringify({ applied: false }))
      }
      if (path === '/api/me')
        return new Response(
          JSON.stringify({
            uid: U1,
            accounts: [{ id: 'c0test', name: 'Golden Test', role: 'owner' }],
          })
        )
      return new Response(
        JSON.stringify({
          role: 'owner',
          boxes: [{ id: 'c0test', label: 'Golden Test' }],
          seatsIncluded: null,
          members: [
            {
              uid: U1,
              email: 'sam@example.test',
              name: 'Sam',
              role: 'owner',
              boxes: [],
            },
            {
              uid: U2,
              email: 'lou@example.test',
              name: 'Lou',
              role: 'member',
              boxes: ['c0test'],
              blockedFrom: [],
            },
          ],
        })
      )
    })
    const s = await renderRoute('/team', {})
    await userEvent.click(s.getByText('Sam', { exact: true }))
    await expect
      .element(s.getByRole('switch', { name: 'Sam can open Golden Test' }))
      .toBeVisible()
    expect(s.getByRole('button', { name: 'Block' }).elements()).toHaveLength(0)

    await userEvent.click(s.getByText('Lou', { exact: true }))
    await userEvent.click(s.getByRole('button', { name: 'Block' }))
    await expect
      .poll(() => writes)
      .toContain(`PUT /api/accounts/c0test/boxes/c0test/blocked/${U2}`)
    const lou = s.getByRole('switch', { name: 'Lou can open Golden Test' })
    await expect.element(lou).not.toBeChecked()
    await expect.element(lou).toBeDisabled()
    await expect.element(s.getByText('Hidden and blocked')).toBeVisible()

    await userEvent.click(s.getByRole('button', { name: 'Unblock' }))
    await expect
      .poll(() => writes)
      .toContain(`DELETE /api/accounts/c0test/boxes/c0test/blocked/${U2}`)
  })
  it('saves an agent switch to the box user list, and picks the account', async () => {
    const writes: string[] = []
    let fail = false
    const accounts = [
      { id: 'c235hc', name: 'Arc Forge', role: 'owner' },
      { id: 'c0test', name: 'Golden Test', role: 'owner' },
    ]
    vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
      if (init?.method) {
        writes.push(`${init.method} ${path} ${init.body}`)
        return new Response(
          JSON.stringify(fail ? { error: 'not a member' } : { applied: false }),
          { status: fail ? 404 : 200 }
        )
      }
      if (path === '/api/me') return new Response(JSON.stringify({ accounts }))
      const id = path.split('/')[3]
      return new Response(
        JSON.stringify({
          role: 'owner',
          boxes: [{ id, label: id === 'c0test' ? 'Golden Test' : 'Team box' }],
          seatsIncluded: null,
          members: [
            {
              uid: U1,
              email: 'sam@example.test',
              name: 'Sam',
              role: 'owner',
              boxes: [],
            },
            {
              uid: U2,
              email: 'lou@example.test',
              name: 'Lou',
              role: 'member',
              boxes: [id],
            },
          ],
        })
      )
    })
    const s = await renderRoute('/team', {})
    await expect.element(s.getByLabelText('Account')).toHaveValue('c235hc')
    await userEvent.selectOptions(s.getByLabelText('Account'), 'c0test')
    await userEvent.click(s.getByText('Sam', { exact: true }))
    const sam = s.getByRole('switch', { name: 'Sam can open Golden Test' })
    await userEvent.click(sam)
    // An Owner administers the agent; a Member only uses it.
    await expect
      .poll(() => writes)
      .toContain(
        `PUT /api/accounts/c0test/boxes/c0test/users/${U1} {"level":"administer"}`
      )
    await expect.element(sam).toBeChecked()

    await userEvent.click(s.getByText('Lou', { exact: true }))
    const lou = s.getByRole('switch', { name: 'Lou can open Golden Test' })
    await userEvent.click(lou)
    await expect
      .poll(() => writes)
      .toContain(`DELETE /api/accounts/c0test/boxes/c0test/users/${U2} {}`)
    await userEvent.click(lou)
    await expect
      .poll(() => writes)
      .toContain(
        `PUT /api/accounts/c0test/boxes/c0test/users/${U2} {"level":"operate"}`
      )

    // A refusal puts the switch back.
    fail = true
    await userEvent.click(lou)
    await expect.element(lou).toBeChecked()
    await expect.element(s.getByText('Not saved: not a member')).toBeVisible()
  })
})

const U1 = '11111111-1111-4111-8111-111111111111'
const U2 = '22222222-2222-4222-8222-222222222222'

describe('Team activity', () => {
  it('shows an Owner the last changes, with Arc Forge support marked', async () => {
    vi.stubGlobal('fetch', async (path: string) =>
      Response.json(
        path === '/api/accounts/c7k2mq/activity'
          ? {
              activity: [
                {
                  at: Date.UTC(2026, 10, 23, 9, 5),
                  action: 'role.set',
                  target: 'Lou admin',
                  by: 'Arc Forge support (Samuel)',
                  staff: true,
                },
                {
                  at: Date.UTC(2026, 10, 22, 8, 0),
                  action: 'member.invite',
                  target: 'new@acme.example',
                  by: 'Kim',
                  staff: false,
                },
              ],
            }
          : {}
      )
    )
    const s = await renderRoute('/team', {
      team: {
        ...demoTeam,
        account: { id: 'c7k2mq', name: 'Acme', role: 'owner' },
      },
    })
    await expect
      .element(s.getByText('Arc Forge support (Samuel)'))
      .toBeVisible()
    await expect.element(s.getByText('Changed a role Lou admin')).toBeVisible()
    await expect.element(s.getByText('Invited new@acme.example')).toBeVisible()
  })

  it('shows no activity to a Member', async () => {
    const s = await renderRoute('/team', {
      team: {
        ...demoTeam,
        account: { id: 'c7k2mq', name: 'Acme', role: 'member' },
      },
    })
    await expect.element(s.getByText('Jordan Lee')).toBeVisible()
    await expect
      .element(s.getByRole('heading', { name: 'Activity' }))
      .not.toBeInTheDocument()
  })
})
