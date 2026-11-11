import { describe, expect, it } from 'vitest'
import {
  encodePassphrase,
  makePassphrase,
  recoverySheet,
  secretsPageUrl,
  storeName,
} from './backup-passphrase'

describe('backup passphrase', () => {
  it('has 200 bits in 8 groups of 5 easy-to-read characters', () => {
    const p = makePassphrase()
    expect(p).toMatch(/^([0-9A-HJKMNP-TV-Z]{5}-){7}[0-9A-HJKMNP-TV-Z]{5}$/)
  })

  it('is new each time', () => {
    const seen = new Set(Array.from({ length: 50 }, makePassphrase))
    expect(seen.size).toBe(50)
  })

  it('encodes every bit (known values)', () => {
    expect(encodePassphrase(new Uint8Array(25))).toBe(
      '00000-00000-00000-00000-00000-00000-00000-00000'
    )
    expect(encodePassphrase(new Uint8Array(25).fill(255))).toBe(
      'ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ-ZZZZZ'
    )
  })

  it('points at the stock Secrets page of the claw', () => {
    expect(secretsPageUrl('https://c7k2mq.arcforge.space/')).toBe(
      'https://c7k2mq.arcforge.space/settings/secrets'
    )
  })

  it('puts the name and the rebuild rule on the sheet', () => {
    const sheet = recoverySheet({
      label: 'Acme',
      host: 'acme.example.test',
      passphrase: 'ABCDE-FGHJK',
      date: '2026-11-11',
    })
    expect(sheet).toContain('ABCDE-FGHJK')
    expect(sheet).toContain(storeName)
    expect(sheet).toContain('SAME passphrase')
  })
})
