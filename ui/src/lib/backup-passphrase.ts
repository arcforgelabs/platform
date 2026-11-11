// The customer's backup passphrase (Samuel, 11 Nov 2026: the customer holds
// it, Arc Forge keeps no copy). It is made here, in the browser, from the
// Web Crypto random source. It never goes to the Worker or to storage.

// Crockford base 32: no I, L, O or U, so a person cannot misread it.
const alphabet = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'

// 25 random bytes = 200 bits = 40 characters, in 8 groups of 5.
const passphraseBytes = 25

export function encodePassphrase(bytes: Uint8Array): string {
  let bits = 0
  let value = 0
  let out = ''
  for (const byte of bytes) {
    value = (value << 8) | byte
    bits += 8
    while (bits >= 5) {
      out += alphabet[(value >>> (bits - 5)) & 31]
      bits -= 5
    }
  }
  if (bits > 0) out += alphabet[(value << (5 - bits)) & 31]
  return out.match(/.{1,5}/g)!.join('-')
}

export function makePassphrase(): string {
  const bytes = new Uint8Array(passphraseBytes)
  crypto.getRandomValues(bytes)
  return encodePassphrase(bytes)
}

// The stock OpenClaw secret store name that the box reads (platform role
// default openclaw_gateway_backup_passphrase_name).
export const storeName = 'OPENCLAW_STORAGE_PASSPHRASE'

// The stock Control UI page where an admin adds a protected secret.
export function secretsPageUrl(clawUrl: string): string {
  return new URL('settings/secrets', clawUrl).toString()
}

// A plain text sheet the customer can keep in a safe place.
export function recoverySheet(p: {
  label: string
  host: string
  passphrase: string
  date: string
}): string {
  return [
    `Backup passphrase for ${p.label} (${p.host})`,
    `Made on ${p.date}`,
    '',
    p.passphrase,
    '',
    'Keep this in your password manager or another safe place.',
    'Arc Forge does not keep a copy. Without it, nobody can open your backups.',
    '',
    'To use it: open your claw, go to Settings > Secrets, and add a',
    `protected secret named ${storeName} with this value.`,
    'If your claw is rebuilt, add the SAME passphrase to the new claw.',
    '',
  ].join('\n')
}
