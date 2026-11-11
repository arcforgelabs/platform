import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { demoTeam } from '@/lib/demo-data'

afterEach(() => vi.unstubAllGlobals())

describe('Team page', () => {
  it('counts seats, finds a person and shows agent access on a tap', async () => {
    const s = await renderRoute('/team', { team: demoTeam })
    await expect.element(s.getByText('4 of 10 seats used.')).toBeVisible()

<<<<<<< HEAD
    await s.getByRole('searchbox').fill('priya')
    await expect.element(s.getByText('Sam Ortiz')).not.toBeInTheDocument()
    await s.getByRole('searchbox').fill('')

    // An owner can always open every claw: the switch is locked on.
=======
    // No role opens a claw by itself: the Owner's switch works like anyone's.
>>>>>>> 0d152ea (feat(console): team route and live Team page (#821, 2.4))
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
})
