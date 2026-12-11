import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Cable, Download, Unplug } from 'lucide-react'
import type { AccountSummary } from '@/lib/accounts-api'
import {
  localGatewayRequest as request,
  localGatewaysPath,
  localGatewaysQuery,
} from '@/lib/local-gateways-api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'

type PairingProof = { version: 1; name: string; key: string; signature: string }

function readPairingProof(text: string, name: string): PairingProof {
  const message = 'Choose the JSON response file created by this setup.'
  let value: unknown
  try {
    value = JSON.parse(text)
  } catch {
    throw new Error(message)
  }
  if (
    typeof value !== 'object' ||
    value === null ||
    !('version' in value) ||
    value.version !== 1 ||
    !('name' in value) ||
    value.name !== name ||
    !('key' in value) ||
    typeof value.key !== 'string' ||
    !/^[a-zA-Z0-9_-]{43}$/.test(value.key) ||
    !('signature' in value) ||
    typeof value.signature !== 'string' ||
    !/^[a-zA-Z0-9_-]{86}$/.test(value.signature) ||
    Object.keys(value).length !== 4
  )
    throw new Error(message)
  return { version: 1, name, key: value.key, signature: value.signature }
}

function setupFilename(pairing: string) {
  return `arcforge-local-connect-${pairing}.mjs`
}

export function LocalGateway({
  account,
  accountName,
  canManage,
}: {
  account: string
  accountName: string
  canManage: boolean
}) {
  const path = localGatewaysPath(account)
  const options = localGatewaysQuery(account)
  const client = useQueryClient()
  const list = useQuery(options)
  const [pairing, setPairing] = useState('')
  const [name, setName] = useState('')
  const [proof, setProof] = useState<PairingProof | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function act(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
      await client.invalidateQueries({ queryKey: options.queryKey })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Request failed.')
    } finally {
      setBusy(false)
    }
  }

  async function downloadSetup() {
    const gatewayName = name.trim()
    if (!/^[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,63}$/.test(gatewayName)) {
      throw new Error(
        'Enter a name up to 64 characters using letters, numbers, spaces, dots, dashes or underscores.'
      )
    }
    const response = await fetch('/arcforge-local-pair.mjs')
    if (!response.ok) throw new Error('Could not download the setup helper.')
    const source = await response.text()
    if (!source.startsWith('#!/usr/bin/env node')) {
      throw new Error('Could not download the setup helper.')
    }
    const helper = source.replace(/^#![^\n]*\n/, '')
    const challenge = await request<{ pairing: string }>(path, 'POST', {})
    if (
      !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(challenge.pairing)
    ) {
      throw new Error('Could not create a pairing request.')
    }
    const args = JSON.stringify([account, challenge.pairing, gatewayName])
    const script = `process.argv.splice(2, process.argv.length - 2, ...${args})\n${helper}`
    const url = URL.createObjectURL(
      new Blob([script], { type: 'text/javascript' })
    )
    const link = document.createElement('a')
    link.href = url
    link.download = setupFilename(challenge.pairing)
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    setPairing(challenge.pairing)
    setProof(null)
  }

  return (
    <section
      className='min-w-0 space-y-4'
      aria-label={`Local Gateways for ${accountName}`}
    >
      {list.isError && (
        <p role='alert' className='text-sm text-destructive'>
          Could not load Local Gateways.
        </p>
      )}
      {!!list.data?.length && (
        <ul className='divide-y rounded-lg border'>
          {list.data.map((gateway) => (
            <li
              key={gateway.id}
              className='flex items-center justify-between gap-3 px-3 py-2 text-sm'
            >
              <span className='flex min-w-0 items-center gap-2'>
                <span
                  aria-hidden
                  className='size-2 shrink-0 rounded-full bg-emerald-500'
                />
                <span className='truncate font-medium'>{gateway.name}</span>
                <span className='text-muted-foreground'>Paired</span>
              </span>
              {canManage && (
                <Button
                  size='sm'
                  variant='ghost'
                  disabled={busy}
                  aria-label={`Disconnect ${gateway.name}`}
                  onClick={() =>
                    void act(async () => {
                      await request(path + '/' + gateway.id, 'DELETE')
                    })
                  }
                >
                  <Unplug />
                  Disconnect
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {list.data?.length === 0 && !canManage && (
        <p className='text-sm text-muted-foreground'>
          No Local Gateways are paired to this account yet.
        </p>
      )}
      {canManage && (
        <div className='space-y-2'>
          <label className='block space-y-1 text-sm'>
            <span>Local agent name</span>
            <Input
              value={name}
              maxLength={64}
              placeholder='My local agent'
              disabled={busy || !!pairing}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <Button
            disabled={busy || !name.trim()}
            onClick={() => void act(downloadSetup)}
          >
            <Download /> {pairing ? 'Download a fresh setup' : 'Download setup'}
          </Button>
        </div>
      )}
      {pairing && canManage && (
        <ol className='space-y-4 text-sm'>
          <Step n={1} title='Run setup on the Linux machine that runs OpenClaw'>
            <pre className='overflow-auto rounded-md bg-muted px-3 py-2 font-mono text-xs'>
              node {setupFilename(pairing)} &gt; arcforge-local-response.json
            </pre>
            <p className='text-xs text-muted-foreground'>
              Run from the download folder as the user that runs OpenClaw. The
              setup expires after 5 minutes.
            </p>
          </Step>
          <Step n={2} title='Choose the response file'>
            <Input
              key={pairing}
              aria-label='Pairing response file'
              type='file'
              accept='.json,application/json'
              disabled={busy}
              onChange={(event) => {
                const file = event.target.files?.[0]
                setProof(null)
                if (!file) return
                void act(async () => {
                  if (file.size > 4096)
                    throw new Error(
                      'Choose the response file created by setup.'
                    )
                  setProof(readPairingProof(await file.text(), name.trim()))
                })
              }}
            />
            <Button
              disabled={busy || !proof}
              onClick={() =>
                void act(async () => {
                  if (!proof) return
                  await request(path + '/' + pairing, 'PUT', proof)
                  setPairing('')
                  setProof(null)
                })
              }
            >
              Confirm pairing
            </Button>
          </Step>
        </ol>
      )}
      {error && (
        <p role='alert' className='text-sm text-destructive'>
          {error}
        </p>
      )}
    </section>
  )
}

function Step({
  n,
  title,
  children,
}: {
  n: number
  title: string
  children: React.ReactNode
}) {
  return (
    <li className='flex gap-3'>
      <span
        aria-hidden
        className='flex size-6 shrink-0 items-center justify-center rounded-full border font-number text-xs'
      >
        {n}
      </span>
      <div className='min-w-0 flex-1 space-y-2'>
        <p className='font-medium'>{title}</p>
        {children}
      </div>
    </li>
  )
}

// The Agents page opens this from the Create agent menu, so the page shows
// no panel per account (Samuel, 24 Nov 2026: noisy parts go behind buttons).
export function PairGatewayDialog({
  accounts,
  open,
  onOpenChange,
}: {
  accounts: AccountSummary[]
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const sorted = [...accounts].sort(
    (a, b) => Number(b.role === 'owner') - Number(a.role === 'owner')
  )
  const [chosen, setChosen] = useState('')
  const selected = sorted.find((a) => a.id === chosen) ?? sorted[0]
  if (!selected) return null
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className='max-h-[90dvh] overflow-y-auto sm:max-w-xl [&>*]:min-w-0'>
        <DialogHeader>
          <DialogTitle className='flex items-center gap-2'>
            <Cable className='size-5 text-primary' /> Connect a local agent
          </DialogTitle>
          <DialogDescription>
            Your own Linux machine. Arc Forge gets no access to it.
          </DialogDescription>
        </DialogHeader>
        {sorted.length > 1 && (
          <Select value={selected.id} onValueChange={setChosen}>
            <SelectTrigger aria-label='Account' className='w-full'>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {sorted.map((a) => (
                <SelectItem key={a.id} value={a.id}>
                  {a.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        )}
        <LocalGateway
          key={selected.id}
          account={selected.id}
          accountName={selected.name}
          canManage={selected.role === 'owner'}
        />
      </DialogContent>
    </Dialog>
  )
}
