import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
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
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('pairs a Local Gateway from the Create agent menu, not a panel per account', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json([{ id: 'g1', name: 'studio-box', paired_at: 1 }])
      )
    )
    const s = await renderRoute('/agents', {
      claws,
      me: {
        email: 'jordan@acme.example',
        name: 'Jordan',
        accountsUrl: null,
        accounts: [
          { id: 'c7k2mq', name: 'Acme', role: 'owner' },
          { id: 'd8m3nr', name: 'Beta', role: 'member' },
        ],
      },
    })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    await expect
      .element(s.getByRole('heading', { name: 'Local Gateways' }))
      .not.toBeInTheDocument()
    await s.getByRole('button', { name: 'More ways to add an agent' }).click()
    await expect
      .element(s.getByRole('menuitem', { name: 'Import agent' }))
      .toHaveAttribute('href', '/agents?tool=import')
    await s.getByRole('menuitem', { name: 'Pair a Local Gateway' }).click()
    await expect
      .element(s.getByRole('dialog', { name: 'Pair a Local Gateway' }))
      .toBeVisible()
    await expect.element(s.getByText('studio-box')).toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Disconnect studio-box' }))
      .toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Get a pairing code' }))
      .toBeVisible()
  })

  it('opens each agent at its own address in a new tab', async () => {
    const s = await renderRoute('/agents', { claws })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    const open = s.getByRole('link', { name: 'Open Acme assistant' })
    await expect.element(open).toHaveAttribute('href', claws[0].url)
    await expect.element(open).toHaveAttribute('target', '_blank')
  })

  it('changes the mascot from the agent menu, which has no backup or update item', async () => {
    const put = vi.fn(async (_url: string, init?: RequestInit) =>
      Response.json(JSON.parse(String(init?.body)))
    )
    vi.stubGlobal('fetch', put)
    const s = await renderRoute('/agents', {
      claws: [
        {
          ...claws[0],
          appearance: { style: 'pixel', palette: 'blue', mascot: 'cat' },
        },
      ],
      backups: [
        {
          claw: 'acme',
          label: 'Acme assistant',
          state: 'on',
          every: '6 h',
          keeps: '30 days',
          points: [],
        },
      ],
    })
    await s.getByRole('button', { name: 'More for Acme assistant' }).click()
    await expect
      .element(s.getByRole('menuitem', { name: 'Support access' }))
      .toBeVisible()
    expect(
      s.getByRole('menuitem', { name: 'View backups' }).elements()
    ).toHaveLength(0)
    expect(
      s.getByRole('menuitem', { name: 'Update OpenClaw' }).elements()
    ).toHaveLength(0)
    await s.getByRole('menuitem', { name: 'Change mascot' }).click()
    await expect
      .element(s.getByRole('radio', { name: 'Cat' }))
      .toHaveAttribute('aria-checked', 'true')
    await s.getByRole('radio', { name: 'Owl' }).click()
    await expect.element(s.getByRole('dialog')).not.toBeInTheDocument()
    expect(put).toHaveBeenCalledWith(
      '/api/claws/acme/mascot',
      expect.objectContaining({ method: 'PUT', body: '{"mascot":"owl"}' })
    )
    await expect
      .poll(() =>
        s.container
          .querySelector('canvas[data-mascot]')
          ?.getAttribute('data-mascot')
      )
      .toBe('owl')
  })

  it('offers no management menu on an agent the person does not manage', async () => {
    const user = await renderRoute('/agents', { claws, backups: [] })
    await expect
      .element(user.getByRole('link', { name: 'Open Acme assistant' }))
      .toBeInTheDocument()
    await expect
      .element(user.getByRole('button', { name: 'More for Acme assistant' }))
      .not.toBeInTheDocument()
  })

  it('shows no update line on the card for now', async () => {
    const box = {
      claw: 'acme',
      label: 'Acme assistant',
      state: 'on',
      every: '6 h',
      keeps: '7 daily, 4 weekly, 12 monthly',
      points: [],
    }
    const s = await renderRoute('/agents', {
      claws,
      backups: [
        {
          ...box,
          job: { kind: 'update', state: 'running' },
          update: { state: 'running', at: '2026-11-18T08:00:00Z' },
        },
      ],
    })
    await expect.element(s.getByText('Acme assistant')).toBeVisible()
    // Samuel, 24 Nov 2026: no update line until updates are worked out.
    expect(s.getByText('OpenClaw update running').elements()).toHaveLength(0)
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
        s.getByText('Create one, or ask your Arc Forge contact to add you.')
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

  it('counts an agent that reports no status as unknown, not offline', async () => {
    const quiet: Claw[] = [
      { name: 'ops', label: 'Acme ops', url: 'https://ops.example.test/' },
    ]
    const s = await renderRoute('/agents', { claws: quiet })
    await expect
      .element(s.getByRole('button', { name: /^Offline\s*0$/ }))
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
    await expect
      .element(s.getByRole('list', { name: 'Agents', exact: true }))
      .toBeInTheDocument()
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
