import { renderRoute } from '@/test/render-route'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Claw } from '@/lib/api'

const claws: Claw[] = [
  { name: 'cqrs00', label: 'Quarry', url: 'https://cqrs00.example.test/' },
]
const REQ = '0f8fad5b-d9cb-469f-a165-70867728950e'

function devices(canApprove: boolean) {
  return {
    box: 'cqrs00',
    url: 'https://cqrs00.example.test/',
    can_approve: canApprove,
    checked_at: 1764000000000,
    requests: [
      {
        id: REQ,
        device_id: 'ab'.repeat(32),
        name: 'Sam laptop',
        platform: 'linux',
        requested_at: 1764000000000,
      },
    ],
    devices: [
      {
        id: 'cd'.repeat(32),
        name: 'Office PC',
        platform: 'windows',
        connected: true,
        last_seen: 1764000000000,
      },
    ],
    refused: canApprove
      ? [{ device_id: 'ef'.repeat(32), name: 'Old phone', refused_at: 1 }]
      : [],
    job: null,
    last: null as null | { kind: string; state: string; at: number },
  }
}

function serve(
  role: 'owner' | 'member',
  sent: string[],
  last: ReturnType<typeof devices>['last'] = null
) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method && init.method !== 'GET') {
        sent.push(`${init.method} ${url} ${init.body ?? ''}`)
        return Response.json({ state: 'queued' }, { status: 202 })
      }
      if (url.endsWith('/boxes'))
        return Response.json({ boxes: [{ id: 'cqrs00', label: 'Quarry' }] })
      if (url.endsWith('/devices'))
        return Response.json({ ...devices(role === 'owner'), last })
      return Response.json([])
    })
  )
  return renderRoute('/agents', {
    claws,
    me: {
      email: 'jordan@acme.example',
      name: 'Jordan',
      accountsUrl: null,
      accounts: [{ id: 'cqrs00', name: 'Quarry', role }],
    },
  })
}

async function open(s: Awaited<ReturnType<typeof serve>>) {
  await s.getByRole('button', { name: 'More ways to add an agent' }).click()
  await s.getByRole('menuitem', { name: 'Connect a computer' }).click()
  await expect
    .element(s.getByRole('dialog', { name: 'Connect a computer' }))
    .toBeVisible()
}

describe('Connect a computer', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('an Owner connects their own computer and approves another person', async () => {
    const sent: string[] = []
    const s = await serve('owner', sent)
    await open(s)
    await expect
      .element(s.getByRole('link', { name: 'Windows', exact: true }))
      .toHaveAttribute(
        'href',
        'https://github.com/arcforgelabs/openclaw/releases/download/desktop-v2026.12.16-arcforge.2/arc-forge-openclaw-windows_2026.12.16-arcforge.2_x64.zip'
      )
    await expect
      .element(s.getByRole('link', { name: 'Windows guide and checksums' }))
      .toHaveAttribute(
        'href',
        'https://github.com/arcforgelabs/openclaw/releases/tag/desktop-v2026.12.16-arcforge.2'
      )
    await expect
      .element(s.getByRole('link', { name: 'Windows Companion' }))
      .toHaveAttribute(
        'href',
        'https://github.com/openclaw/openclaw-windows-node/releases/latest/download/OpenClawCompanion-Setup-x64.exe'
      )
    await expect
      .element(s.getByRole('link', { name: 'WSL', exact: true }))
      .not.toBeInTheDocument()
    await expect
      .element(s.getByRole('link', { name: 'Ubuntu', exact: true }))
      .toHaveAttribute(
        'href',
        'https://github.com/arcforgelabs/openclaw/releases/download/desktop-v2026.12.4-arcforge.5/arc-forge-openclaw-linux-native_2026.12.4-arcforge.5_amd64.deb'
      )
    await expect
      .element(s.getByRole('link', { name: 'Ubuntu guide and checksums' }))
      .toHaveAttribute(
        'href',
        'https://github.com/arcforgelabs/openclaw/releases/tag/desktop-v2026.12.4-arcforge.5'
      )
    // The desktop apps pass Access with the person's WARP sign-in.
    await expect
      .element(s.getByRole('link', { name: 'Cloudflare One' }))
      .toBeVisible()
    await expect.element(s.getByText('arcforgelabs')).toBeVisible()
    await expect
      .element(s.getByRole('link', { name: 'open browser chat' }))
      .toHaveAttribute('href', 'https://cqrs00.example.test/')
    await s.getByRole('button', { name: 'Connect this computer' }).click()
    await s.getByRole('button', { name: 'Approve Sam laptop' }).click()
    await s.getByRole('button', { name: 'Remove Office PC' }).click()
    await s
      .getByRole('button', { name: 'Allow Old phone to ask again' })
      .click()
    expect(sent).toEqual([
      'POST /api/accounts/cqrs00/boxes/cqrs00/devices/connect {}',
      `POST /api/accounts/cqrs00/boxes/cqrs00/devices/requests/${REQ} {"action":"approve"}`,
      `DELETE /api/accounts/cqrs00/boxes/cqrs00/devices/${'cd'.repeat(32)} `,
      `DELETE /api/accounts/cqrs00/boxes/cqrs00/devices/refusals/${'ef'.repeat(32)} `,
    ])
  })

  it('a Member sees the steps and waits; they cannot approve', async () => {
    const s = await serve('member', [])
    await open(s)
    await expect
      .element(
        s.getByText('An Owner or Admin must approve your computer.', {
          exact: false,
        })
      )
      .toBeVisible()
    await expect
      .element(s.getByRole('button', { name: 'Connect this computer' }))
      .not.toBeInTheDocument()
    await expect
      .element(s.getByRole('button', { name: 'Approve Sam laptop' }))
      .not.toBeInTheDocument()
  })

  it('says when the last check failed on the box', async () => {
    const s = await serve('member', [], {
      kind: 'devices',
      state: 'failed',
      at: 1764000000000,
    })
    await open(s)
    await expect
      .element(s.getByText('The last check did not finish.', { exact: false }))
      .toBeVisible()
  })

  it('copies Gateway setup details without making a pairing request', async () => {
    const sent: string[] = []
    const s = await serve('member', sent)
    const writeText = vi
      .spyOn(navigator.clipboard, 'writeText')
      .mockResolvedValue()
    try {
      await open(s)
      await s.getByRole('button', { name: 'Copy setup prompt' }).click()
      await expect.element(s.getByText('Prompt copied.')).toBeVisible()
      expect(writeText).toHaveBeenCalledOnce()
      const prompt = writeText.mock.calls[0][0]
      expect(prompt).toContain('https://cqrs00.example.test/')
      expect(prompt).not.toMatch(/wsl/i)
      expect(prompt).toContain(
        'https://github.com/arcforgelabs/openclaw/releases/download/desktop-v2026.12.16-arcforge.2/arc-forge-openclaw-windows_2026.12.16-arcforge.2_x64.zip'
      )
      expect(prompt).toContain(
        'https://github.com/arcforgelabs/openclaw/releases/tag/desktop-v2026.12.16-arcforge.2'
      )
      expect(prompt).toContain('ArcForgeOpenClaw.exe')
      expect(prompt).toContain('arc-forge-openclaw-linux-native_')
      expect(prompt).toContain('ask an Owner or Admin')
      expect(prompt).toContain(
        'Keep passwords, tokens, and setup links out of chat'
      )
      expect(sent).toEqual([])
    } finally {
      writeText.mockRestore()
    }
  })
})
