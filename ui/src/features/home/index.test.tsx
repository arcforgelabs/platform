import '@/styles/index.css'
import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { demoUsage } from '@/lib/demo-data'

const agent = {
  name: 'acme',
  label: 'Acme assistant',
  url: 'https://acme.example.test/',
  status: 'online',
}

describe('Home agent card', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('waits for the agent list before showing the customer’s agent', async () => {
    let finish!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => {
      finish = resolve
    })
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url === '/api/me/claws' ? pending : Response.json({})
      )
    )

    const screen = await renderRoute('/', { usage: demoUsage })
    await expect
      .element(screen.getByRole('heading', { name: 'Loading agents' }))
      .toBeVisible()
    await expect
      .element(screen.getByText('No agent yet'))
      .not.toBeInTheDocument()
    await expect
      .element(screen.getByRole('link', { name: 'Create agent' }))
      .not.toBeInTheDocument()

    finish(Response.json({ claws: [agent] }))
    await expect
      .element(screen.getByRole('heading', { name: 'Acme assistant' }))
      .toBeVisible()
    await expect
      .element(screen.getByRole('link', { name: 'Open agent' }))
      .toHaveAttribute('href', 'https://acme.example.test/')
    await expect
      .element(screen.getByRole('heading', { name: 'Loading agents' }))
      .not.toBeInTheDocument()
  })

  it('shows an empty card only after a successful empty response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        Response.json(url === '/api/me/claws' ? { claws: [] } : {})
      )
    )
    const screen = await renderRoute('/', { usage: demoUsage })
    await expect
      .element(screen.getByRole('heading', { name: 'No agent yet' }))
      .toBeVisible()
    await expect
      .element(screen.getByRole('link', { name: 'Create agent' }))
      .toHaveAttribute('href', '/create-agent')
  })

  it('announces a failure and keeps the retry button focused if retry fails', async () => {
    let respond = () => Promise.resolve(new Response(null, { status: 503 }))
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (url !== '/api/me/claws') return Response.json({})
        return respond()
      })
    )
    const screen = await renderRoute('/', { usage: demoUsage })
    await expect
      .element(screen.getByRole('heading', { name: 'Couldn’t load agents' }))
      .toBeVisible()
    await expect
      .element(screen.getByText('No agent yet'))
      .not.toBeInTheDocument()
    await expect
      .element(
        screen
          .getByRole('status')
          .filter({ hasText: 'Couldn’t load agents. Try again.' })
      )
      .toBeInTheDocument()

    let finish!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => {
      finish = resolve
    })
    respond = () => pending
    await screen.getByRole('button', { name: 'Try again' }).click()
    await expect
      .element(screen.getByRole('button', { name: 'Retrying' }))
      .toHaveFocus()
    finish(new Response(null, { status: 503 }))
    await expect
      .element(screen.getByRole('button', { name: 'Try again' }))
      .toHaveFocus()

    respond = () => Promise.resolve(Response.json({ claws: [] }))
    await screen.getByRole('button', { name: 'Try again' }).click()
    await expect
      .element(screen.getByRole('heading', { name: 'No agent yet' }))
      .toBeVisible()
  })

  it('keeps the last loaded agent when a background refresh fails', async () => {
    let finish!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => {
      finish = resolve
    })
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) =>
        url === '/api/me/claws' ? pending : Response.json({})
      )
    )
    const screen = await renderRoute('/', { usage: demoUsage, claws: [agent] })
    const refresh = screen.router.options.context.queryClient.invalidateQueries(
      { queryKey: ['claws'] }
    )
    await expect
      .element(screen.getByRole('link', { name: 'Open agent' }))
      .toBeVisible()
    finish(new Response(null, { status: 503 }))
    await refresh
    await expect
      .element(screen.getByRole('link', { name: 'Open agent' }))
      .toBeVisible()
    await expect
      .element(screen.getByRole('heading', { name: 'Couldn’t load agents' }))
      .not.toBeInTheDocument()
  })
})
