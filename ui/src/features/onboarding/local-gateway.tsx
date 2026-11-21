import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Button } from '@/components/ui/button'

type Paired = { id: string; name: string; paired_at: number }

async function request<T>(
  path: string,
  method = 'GET',
  body?: unknown
): Promise<T> {
  const response = await fetch(path, {
    method,
    headers:
      body === undefined ? undefined : { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new Error(data?.error ?? 'The Local Gateway request failed.')
  }
  return response.json()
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
  const path =
    '/api/accounts/' + encodeURIComponent(account) + '/local-gateways'
  const queryKey = ['local-gateways', account, path]
  const client = useQueryClient()
  const list = useQuery({ queryKey, queryFn: () => request<Paired[]>(path) })
  const [pairing, setPairing] = useState('')
  const [proof, setProof] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function act(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await action()
      await client.invalidateQueries({ queryKey })
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Request failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section
      className='space-y-4 p-4'
      aria-label={`Local Gateways for ${accountName}`}
    >
      <p>
        Connect a Gateway you run on Linux. This does not grant Arc Forge access
        to your machine.
      </p>
      {list.isError && <p role='alert'>Could not load Local Gateways.</p>}
      {list.data?.map((gateway) => (
        <div key={gateway.id} className='flex items-center gap-3'>
          <span>{gateway.name} · Paired</span>
          {canManage && (
            <Button
              variant='outline'
              disabled={busy}
              onClick={() =>
                void act(async () => {
                  await request(path + '/' + gateway.id, 'DELETE')
                })
              }
            >
              Disconnect {gateway.name}
            </Button>
          )}
        </div>
      ))}
      {list.data?.length === 0 && !canManage && (
        <p>No Local Gateways are paired to this account yet.</p>
      )}
      {canManage && (
        <Button
          disabled={busy}
          onClick={() =>
            void act(async () => {
              const challenge = await request<{ pairing: string }>(
                path,
                'POST',
                {}
              )
              setPairing(challenge.pairing)
              setProof('')
            })
          }
        >
          {pairing ? 'Get a new pairing code' : 'Pair a Local Gateway'}
        </Button>
      )}
      {pairing && canManage && (
        <div className='space-y-3'>
          <p>
            Download the pairing helper and run it on the Linux machine as the
            OpenClaw service user. The code expires in five minutes.
          </p>
          <a className='underline' href='/arcforge-local-pair.mjs' download>
            Download pairing helper
          </a>
          <pre className='overflow-auto'>
            {'node arcforge-local-pair.mjs ' +
              account +
              ' ' +
              pairing +
              ' "Gateway name"'}
          </pre>
          <label className='block'>
            Pairing response
            <textarea
              className='block w-full rounded border p-2'
              value={proof}
              onChange={(event) => setProof(event.target.value)}
            />
          </label>
          <Button
            disabled={busy || !proof.trim()}
            onClick={() =>
              void act(async () => {
                let value: unknown
                try {
                  value = JSON.parse(proof)
                } catch {
                  throw new Error(
                    'Paste the JSON response printed by the helper.'
                  )
                }
                await request(path + '/' + pairing, 'PUT', value)
                setPairing('')
                setProof('')
              })
            }
          >
            Confirm pairing
          </Button>
        </div>
      )}
      {error && <p role='alert'>{error}</p>}
    </section>
  )
}
