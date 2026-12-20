import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'

afterEach(() => vi.unstubAllGlobals())
const target = '33333333-3333-4333-8333-333333333333'
const base = '/api/accounts/c7k2mq'
function directory(
  role = 'owner',
  status = 200,
  blocked = false,
  staffRoster = false
) {
  const seen: string[] = []
  const account = { id: 'c7k2mq', name: 'Acme', role }
  const members = [
    { uid: 'me', name: 'Kim', role },
    { uid: 'owner', name: 'Uma', role: 'owner' },
    { uid: 'admin', name: 'Jo', role: 'admin' },
    {
      uid: target,
      name: 'Lee',
      role: 'member',
      email: 'lee@acme.example',
      boxes: [],
    },
  ]
  const boxes = [
    {
      id: 'b7k2mq',
      label: 'Sales',
      users: staffRoster ? [{ uid: 'admin', level: 'operate' }] : [],
      blocked: blocked ? [target] : [],
    },
  ]
  vi.stubGlobal('fetch', async (path: string, init?: RequestInit) => {
    if (init?.method) {
      seen.push([init.method, path, init.body].join(' '))
      return Response.json({ applied: false }, { status })
    }
    seen.push(path)
    if (path === '/api/me')
      return Response.json({ uid: 'me', accounts: [account] })
    if (path === base + '/team')
      return Response.json({ role, members, boxes, staffRoster })
    if (path === base + '/boxes') return Response.json({ boxes })
    return Response.json({}, { status: 404 })
  })
  return seen
}
describe('Computer access', () => {
  it('keeps staff operator levels visible and leaves membership to the staff roster', async () => {
    directory('owner', 200, false, true)
    const s = await renderRoute('/team', {})
    await userEvent.click(s.getByRole('button', { name: 'Manage Jo' }))
    const dialog = s.getByRole('dialog')
    await expect.element(dialog.getByRole('combobox')).toHaveValue('operate')
    await expect
      .element(dialog.getByRole('button', { name: 'Remove' }))
      .not.toBeInTheDocument()
    await expect
      .element(s.getByRole('button', { name: 'Add member' }))
      .not.toBeInTheDocument()
  })
  it('refuses an unavailable explicit organisation without reading another roster', async () => {
    const seen = directory()
    const s = await renderRoute('/team?account=c7k2mr', {})
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('organisation is unavailable')
    expect(seen).not.toContain(base + '/team')
  })
  it('allows an admin to assign one member to one computer without editing organisation roles', async () => {
    const seen = directory('admin')
    const s = await renderRoute('/team', {})
    await userEvent.click(s.getByRole('button', { name: 'Manage Lee' }))
    await expect
      .element(s.getByRole('button', { name: 'Admin', exact: true }))
      .toBeDisabled()
    await s
      .getByRole('combobox', { name: 'Sales access' })
      .selectOptions('operate')
    await userEvent.click(s.getByRole('button', { name: 'Save changes' }))
    await expect
      .poll(() => seen)
      .toContain(
        'PUT ' + base + '/boxes/b7k2mq/users/' + target + ' {"level":"operate"}'
      )
    expect(seen.filter((x) => x.startsWith('PUT'))).toHaveLength(1)
  })
  it('does not grant a role while unblocking and shows a failed save', async () => {
    const seen = directory('owner', 403, true)
    const s = await renderRoute('/team', {})
    await userEvent.click(s.getByRole('button', { name: 'Manage Lee' }))
    await s
      .getByRole('combobox', { name: 'Sales access' })
      .selectOptions('unblock')
    await userEvent.click(s.getByRole('button', { name: 'Save changes' }))
    await expect
      .element(s.getByRole('alert'))
      .toHaveTextContent('confirm the change')
    expect(seen.filter((x) => /^(DELETE|PUT)/.test(x))).toEqual([
      'DELETE ' + base + '/boxes/b7k2mq/blocked/' + target + ' {}',
    ])
  })
  it('allows an owner to change an organisation role without touching gateway grants', async () => {
    const seen = directory()
    const s = await renderRoute('/team', {})
    await userEvent.click(s.getByRole('button', { name: 'Manage Lee' }))
    await userEvent.click(s.getByRole('button', { name: 'Admin', exact: true }))
    await expect
      .element(s.getByRole('combobox', { name: 'Sales access' }))
      .toBeDisabled()
    await userEvent.click(s.getByRole('button', { name: 'Save changes' }))
    await expect
      .poll(() => seen.filter((x) => x.startsWith('PUT')))
      .toEqual([
        'PUT ' + base + '/members/' + target + '/role {"role":"admin"}',
      ])
  })
  it('requires explicit confirmation before removing a member', async () => {
    const seen = directory()
    const s = await renderRoute('/team', {})
    await userEvent.click(s.getByRole('button', { name: 'Manage Lee' }))
    await userEvent.click(
      s.getByRole('button', { name: 'Remove', exact: true })
    )
    expect(seen.some((x) => x.startsWith('DELETE'))).toBe(false)
    await userEvent.click(s.getByRole('button', { name: 'Confirm removal' }))
    await expect
      .poll(() => seen)
      .toContain('DELETE ' + base + '/members/' + target + ' {}')
  })
  it('excludes self, owners and other admins from admin management', async () => {
    directory('admin')
    const s = await renderRoute('/team', {})
    await expect
      .element(s.getByRole('button', { name: 'Manage Lee' }))
      .toBeVisible()
    for (const name of ['Uma', 'Kim', 'Jo'])
      await expect
        .element(s.getByRole('button', { name: 'Manage ' + name }))
        .not.toBeInTheDocument()
  })
})
