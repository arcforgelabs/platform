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
