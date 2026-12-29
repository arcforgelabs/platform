import { renderRoute } from '@/test/render-route'
import { afterEach, expect, it, vi } from 'vitest'

const me = {
  email: 'jordan@acme.example',
  name: 'jordan',
  accountsUrl: null,
  accounts: [{ id: 'c7k2mq', name: 'Acme', role: 'owner' }],
}

afterEach(() => {
  sessionStorage.removeItem('purchase-intent')
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})
const credit = {
  account: 'c7k2mq',
  order: crypto.randomUUID(),
  quote: 'a'.repeat(64),
  server: 'Vultr test',
  hourlyE8: 10000000,
  backupHourlyE8: 2000000,
  availableE8: 5000000,
  minutes: 30,
  expires: Date.now() + 600000,
  state: 'offered',
  name: null,
  backups: false,
}
it('starts with backups off and checks the combined credit hold before ordering', async () => {
  const orders: unknown[] = []
  let accepted = false
  vi.stubGlobal('fetch', async (_: unknown, init?: RequestInit) => {
    if (init?.method === 'POST') {
      orders.push(JSON.parse(String(init.body)))
      throw Error('lost reply')
    }
    return Response.json({
      products: [],
      credit: accepted
        ? { ...credit, state: 'requested', name: 'Nova' }
        : credit,
    })
  })
  const screen = await renderRoute('/accounts/c7k2mq/buy', { me })
  const buy = screen.getByRole('button', {
    name: 'Reserve credits and create agent',
  })
  await screen.getByLabelText('Agent name').fill('Nova')
  await expect.element(buy).toBeEnabled()
  const checkbox = screen.getByRole('checkbox', { name: /Add backups/ })
  await expect.element(checkbox).not.toBeChecked()
  await checkbox.click()
  await expect.element(buy).toBeDisabled()
  await checkbox.click()
  await buy.click()
  await expect
    .element(screen.getByText(/could not confirm your order/))
    .toBeVisible()
  accepted = true
  await screen.getByRole('button', { name: 'Check status' }).click()
  await expect
    .element(screen.getByText(/Checking credits for this order/))
    .toBeVisible()
  expect(orders).toEqual([
    {
      sku: 'dev-credit',
      request_id: credit.order,
      agent_name: 'Nova',
      backups: false,
      quote_id: credit.quote,
    },
  ])
})
