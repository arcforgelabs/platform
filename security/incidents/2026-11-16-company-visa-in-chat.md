# Incident 2026-11-16: company Visa shown in a project chat screenshot

| Field | Value |
|---|---|
| Date | 16 Nov 2026, 01:38 UTC (12:08 ACDT, UTC+10:30) |
| Type | Payment card exposure |
| Data | Company Visa: full card number, expiry and security code (CVV) |
| Route | A screenshot of a Vercel checkout, posted in the Claude project chat (Platform project) |
| Owner | Samuel |
| Status | **Open.** Card not yet rotated. Samuel chose to rotate later. |

No card digits, expiry, security code, billing address or ABN are recorded here or anywhere else.

## What happened

During the Vercel sign-up, Samuel posted a screenshot of the checkout page in the project chat. The card fields were not masked. The chat and its screenshot are model input and stay in the chat history.

## Action

- [ ] Rotate the company Visa with the bank (cancel and reissue).
- [ ] Update every saved payment method to the new card: Vercel, Linode, Vultr, Stripe, OpenAI, Cloudflare, and every other supplier billed to this card.
- [ ] Check the card statement for charges not made by us, from 16 Nov 2026.

## Lesson

Mask or crop payment fields before a screenshot goes into any chat.
