import { renderRoute } from '@/test/render-route'
import { describe, expect, it, vi } from 'vitest'
import type { Claw } from '@/lib/api'

const claws: Claw[] = [
  {
    name: 'acme',
    label: 'Acme assistant',
    url: 'https://acme.example.test/',
    status: 'online',
  },
]

describe('Agents page', () => {
  it('opens each agent at its own address in a new tab', async () => {
    const s = await renderRoute('/agents', { claws })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    const open = s.getByRole('link', { name: 'Open' })
    await expect.element(open).toHaveAttribute('href', claws[0].url)
    await expect.element(open).toHaveAttribute('target', '_blank')
  })

  it('offers Export on every agent', async () => {
    const post = vi.spyOn(window, 'fetch').mockResolvedValue(
      new Response(JSON.stringify({ request: 'r1', state: 'queued' }), {
        status: 202,
      })
    )
    const s = await renderRoute('/agents', { claws })
    await s.getByRole('button', { name: 'More for Acme assistant' }).click()
    await s.getByRole('menuitem', { name: 'Export a backup' }).click()
    await expect.element(s.getByText(/^Export started/)).toBeVisible()
    expect(post.mock.calls[0][0]).toBe(`/api/claws/${claws[0].name}/export`)
    post.mockRestore()
  })

  it('tells a person with no agents how to get one', async () => {
    const s = await renderRoute('/agents', {
      claws: [],
      me: {
        email: 'jordan@acme.example',
        name: 'Jordan',
        accountsUrl: null,
        accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'owner' }],
      },
    })
    await expect
      .element(
        s.getByText(
          'No agents yet. Create one, or ask your Arc Forge contact to add you.'
        )
      )
      .toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'Create agent' }))
      .toHaveAttribute('href', '/create-agent')
    await s.getByRole('link', { name: 'Create agent' }).click()
    await expect
      .element(s.getByRole('heading', { name: 'Create an agent' }))
      .toBeVisible()
  })

  it('finds an agent by name and keeps the list view on this device', async () => {
    const two: Claw[] = [
      ...claws,
      { name: 'ops', label: 'Acme ops', url: 'https://ops.example.test/' },
    ]
    const s = await renderRoute('/agents', { claws: two })
    await s.getByRole('searchbox').fill('ops')
    await expect.element(s.getByText('Acme ops')).toBeVisible()
    await expect.element(s.getByText('Acme assistant')).not.toBeInTheDocument()

    await s.getByRole('tab', { name: 'List' }).click()
    await expect.element(s.getByRole('table')).toBeInTheDocument()
    expect(localStorage.getItem('agents-view')).toBe('list')
    localStorage.removeItem('agents-view')

    await s.getByRole('searchbox').fill('nothing here')
    await expect
      .element(s.getByText('Nothing matches “nothing here”.'))
      .toBeVisible()
  })

  it('suggests two-step sign-in once, and Skip hides it', async () => {
    localStorage.removeItem('two-step-nudge')
    const me = {
      email: 'jordan@acme.example',
      name: 'jordan',
      accountsUrl: 'https://accounts.example.test/realms/arcforge/account',
    }
    const s = await renderRoute('/agents', { claws, me })
    await expect
      .element(s.getByRole('link', { name: 'Set up' }))
      .toHaveAttribute('href', '/settings/security')
    await s.getByRole('button', { name: 'Skip' }).click()
    await expect
      .element(s.getByText('Turn on two-step sign-in.'))
      .not.toBeInTheDocument()
    expect(localStorage.getItem('two-step-nudge')).toBe('done')
  })

  it('asks again when the person becomes an Owner', async () => {
    localStorage.setItem('two-step-nudge', 'done')
    localStorage.removeItem('two-step-nudge:owner')
    const me = {
      email: 'jordan@acme.example',
      name: 'jordan',
      accountsUrl: 'https://accounts.example.test/realms/arcforge/account',
      accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'owner' as const }],
    }
    const s = await renderRoute('/agents', { claws, me })
    await expect
      .element(s.getByText('You are an Owner.', { exact: false }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Skip' }).click()
    expect(localStorage.getItem('two-step-nudge:owner')).toBe('done')
    localStorage.removeItem('two-step-nudge')
    localStorage.removeItem('two-step-nudge:owner')
  })

  it('says nothing when this sign-in used a second step', async () => {
    localStorage.removeItem('two-step-nudge:admin')
    const me = {
      email: 'jordan@acme.example',
      name: 'jordan',
      accountsUrl: 'https://accounts.example.test/realms/arcforge/account',
      secondStep: true,
      accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'admin' as const }],
    }
    const s = await renderRoute('/agents', { claws, me })
    await expect.element(s.getByRole('heading').first()).toBeVisible()
    expect(s.getByRole('button', { name: 'Skip' }).elements()).toHaveLength(0)
  })
})
