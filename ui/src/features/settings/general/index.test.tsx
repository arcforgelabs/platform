import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'

const account = {
  profile: { email: 'eli@example.test', firstName: 'Eli', lastName: 'Lee' },
  methods: [],
  sessions: [],
  linked: [],
}
const me = (role: 'owner' | 'admin' | 'member') => ({
  email: 'eli@example.test',
  name: 'Eli Lee',
  accountsUrl: null,
  accounts: [{ id: 'c7k2mq', name: 'Eli Lee', role }],
})

describe('General settings', () => {
  it('keeps working controls and hides billing options for a member', async () => {
    const screen = await renderRoute('/settings/general', {
      me: { ...me('member'), uid: 'viewer' },
      'me-account': account,
    })
    await expect
      .element(screen.getByRole('button', { name: 'Email · Agent ready' }))
      .toBeDisabled()
    await expect
      .element(screen.getByRole('button', { name: 'Email · Agent ready' }))
      .toHaveAccessibleDescription('Coming soon')
    await expect
      .element(screen.getByRole('button', { name: 'Email · Billing' }))
      .not.toBeInTheDocument()
    await expect
      .element(screen.getByRole('combobox', { name: 'Theme' }))
      .toBeEnabled()
  })

  afterEach(() => vi.unstubAllGlobals())

  it('shows the organisation apart from the person, and an Owner renames it', async () => {
    const put = vi.fn(async () =>
      Response.json({ id: 'c7k2mq', name: 'Acme Builders' })
    )
    vi.stubGlobal('fetch', put)
    const s = await renderRoute('/settings/general', {
      'me-account': account,
      me: me('owner'),
    })
    await expect
      .element(s.getByRole('heading', { name: 'Organisation' }))
      .toBeVisible()
    await expect.element(s.getByText('Your details')).toBeVisible()
    await s.getByRole('button', { name: 'Rename' }).click()
    await s.getByLabelText('Organisation name').fill('Acme Builders')
    await s.getByRole('button', { name: 'Save' }).click()
    await expect.element(s.getByText('Organisation ID c7k2mq')).toBeVisible()
    expect(put).toHaveBeenCalledWith(
      '/api/accounts/c7k2mq/name',
      expect.objectContaining({
        method: 'PUT',
        body: JSON.stringify({
          name: 'Acme Builders',
          expectedName: 'Eli Lee',
        }),
      })
    )
  })

  it('keeps organisation roles and rename permissions separate', async () => {
    const s = await renderRoute('/settings/general', {
      'me-account': account,
      me: {
        ...me('member'),
        accounts: [
          ...me('member').accounts,
          { id: 'c7k2mn', name: 'Another team', role: 'admin' },
        ],
      },
    })
    await expect.element(s.getByText('Organisation ID c7k2mq')).toBeVisible()
    await expect.element(s.getByText('Organisation ID c7k2mn')).toBeVisible()
    await expect.element(s.getByText('admin', { exact: true })).toBeVisible()
    await expect
      .element(s.getByRole('combobox', { name: 'Theme' }))
      .toBeVisible()
    await s.getByRole('button', { name: 'Rename' }).click()
    await expect
      .element(s.getByLabelText('Organisation name'))
      .toHaveValue('Another team')
  })

  it('shows a User the name with no Rename', async () => {
    const s = await renderRoute('/settings/general', {
      'me-account': account,
      me: me('member'),
    })
    await expect
      .element(s.getByRole('heading', { name: 'Organisation' }))
      .toBeVisible()
    expect(s.getByRole('button', { name: 'Rename' }).elements()).toHaveLength(0)
  })
})
