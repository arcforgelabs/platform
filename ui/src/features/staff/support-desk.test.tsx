import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it } from 'vitest'
import { identifierFrom } from '@/lib/support-desk'

const DESK = 'https://support.example'
const UID = '33333333-3333-4333-8333-333333333333'
const context = (contact: Record<string, unknown>) =>
  JSON.stringify({ event: 'appContext', data: { contact } })
const from = (origin: string, data: unknown) =>
  identifierFrom(DESK, new MessageEvent('message', { origin, data }))

afterEach(() => {
  document.getElementById('support-chat-sdk')?.remove()
})

describe('support desk panel', () => {
  it("takes only the desk's ticket context, and only the contact's identifier", () => {
    expect(from(DESK, context({ identifier: UID }))).toBe(UID)
    // Name, email and attributes come from the customer's browser.
    expect(
      from(
        DESK,
        context({
          email: 'pat@quarry.example',
          custom_attributes: { account_id: 'cqrs00' },
        })
      )
    ).toBe(null)
    expect(from(DESK, context({ identifier: 'not-an-id' }))).toBe(null)
    expect(from('https://evil.example', context({ identifier: UID }))).toBe(
      undefined
    )
    expect(from(DESK, JSON.stringify({ event: 'other' }))).toBe(undefined)
    expect(from(DESK, 'not json')).toBe(undefined)
    expect(from(DESK, { event: 'appContext' })).toBe(undefined)
  })

  it('is for staff only', async () => {
    const s = await renderRoute('/desk-panel', {
      me: { email: 'pat@quarry.example', name: 'pat', accountsUrl: null },
    })
    await expect
      .element(s.getByText('This page is for Arc Forge staff.'))
      .toBeVisible()
  })

  it('waits for the ticket from the desk', async () => {
    const s = await renderRoute('/desk-panel', {
      me: {
        email: 'sam@arcforge.example',
        name: 'sam',
        accountsUrl: null,
        staff: true,
        staffRole: 'support',
        supportDesk: DESK,
      },
    })
    await expect.element(s.getByText('Waiting for the ticket…')).toBeVisible()
  })
})

describe('support chat', () => {
  const customer = {
    email: 'pat@quarry.example',
    name: 'pat',
    accountsUrl: null,
    accounts: [{ id: 'cqrs00', name: 'Quarry', role: 'owner' }],
  }

  it("loads the desk's widget for a customer", async () => {
    const s = await renderRoute('/staff', {
      me: {
        ...customer,
        supportDesk: DESK,
        supportChat: {
          url: DESK,
          websiteToken: 'Hm6bkWekS5UQqSgMVVcUdjxW',
          identifier: UID,
          identifierHash: 'a'.repeat(64),
        },
      },
    })
    await expect
      .element(s.getByText('This page is for Arc Forge staff.'))
      .toBeVisible()
    const script = document.getElementById(
      'support-chat-sdk'
    ) as HTMLScriptElement | null
    expect(script?.src).toBe(`${DESK}/packs/js/sdk.js`)
  })

  it('loads nothing when the desk gives no widget', async () => {
    const s = await renderRoute('/staff', {
      me: { ...customer, supportDesk: DESK, supportChat: null },
    })
    await expect
      .element(s.getByText('This page is for Arc Forge staff.'))
      .toBeVisible()
    expect(document.getElementById('support-chat-sdk')).toBe(null)
  })
})
