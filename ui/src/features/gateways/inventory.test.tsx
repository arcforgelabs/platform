import { renderRoute } from '@/test/render-route'
import { expect, it, vi } from 'vitest'

it('does not load another organisation for a malformed Systems link', async () => {
  const paths: string[] = []
  vi.stubGlobal('fetch', async (url: string) => {
    paths.push(url)
    return Response.json({}, { status: 404 })
  })
  try {
    const s = await renderRoute('/systems?account=bad', {
      claws: [],
      me: {
        email: 'member@example.test',
        accounts: [{ id: 'c7k2mq', role: 'member', name: 'Acme' }],
      },
    })
    await expect
      .element(s.getByText(/This organisation is unavailable/))
      .toBeVisible()
    expect(paths.some((path) => path.endsWith('/systems'))).toBe(false)
  } finally {
    vi.unstubAllGlobals()
  }
})
it('switches the device context and limits backups to authorised machines', async () => {
  vi.stubGlobal('fetch', async (url: string) =>
    url.endsWith('/systems')
      ? Response.json({
          accountId: 'c7k2mq',
          computers: [
            { computerId: 'bbc123', label: 'Sydney', backupClawId: 'bbc123' },
            { computerId: 'bef456', label: 'Tokyo', backupClawId: null },
          ],
        })
      : Response.json({}, { status: 404 })
  )
  try {
    const s = await renderRoute('/systems', {
      claws: [],
      me: {
        email: 'member@example.test',
        accounts: [{ id: 'c7k2mq', role: 'member', name: 'Acme' }],
      },
    })
    await expect
      .element(s.getByRole('heading', { name: 'Sydney' }))
      .toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'View backups' }))
      .toBeVisible()
    await s.getByRole('searchbox', { name: 'Search systems' }).fill('Tokyo')
    await expect
      .element(s.getByRole('heading', { name: 'Tokyo' }))
      .toBeVisible()
    await expect.element(s.getByText('bef456')).toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'View backups' }))
      .not.toBeInTheDocument()
    await expect.element(s.getByText('Sample data')).not.toBeInTheDocument()
  } finally {
    vi.unstubAllGlobals()
  }
})
