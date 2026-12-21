import { expect, it, vi } from 'vitest'
import { supportTitle } from './support-title'

it('limits title input and output and falls back when inference fails', async () => {
  const model = vi
    .fn()
    .mockResolvedValueOnce('Agent offline')
    .mockResolvedValueOnce('Approve access')
    .mockRejectedValueOnce(new Error())
  const body = 'Agent offline. user@example.test token=abcdefghi'
  expect(await supportTitle(body, model)).toBe('Agent offline')
  expect(model.mock.calls[0][0]).toMatchObject({
    symptoms: 'agent offline',
    tools: [],
  })
  expect(await supportTitle(body, model)).toBe('Support request')
  expect(await supportTitle(body, model)).toBe('Support request')
})
