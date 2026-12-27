import { type ComponentProps, type ReactNode, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMe } from '@/lib/api'
import { localGatewayRequest } from '@/lib/local-gateways-api'
import { Button } from '@/components/ui/button'
import { CreateAgent } from '../gateways/create-agent'

type Form = ComponentProps<typeof CreateAgent>
type Catalog = Pick<Form, 'actorId' | 'source' | 'grantRevision'> & {
  enabled: true
  computers: NonNullable<Form['computers']>
  pending: (NonNullable<Form['pending']> & { name: string }) | null
}

export function HostOrder({
  account,
  name,
  setName,
  children,
}: {
  account: string
  name: string
  setName: (next: string) => void
  children: ReactNode
}) {
  const [pairing, setPairing] = useState(false)
  const navigate = useNavigate()
  const enabled = useMe().data?.arcForgeHost === true
  const path = '/api/accounts/' + encodeURIComponent(account) + '/host-orders'
  const catalog = useQuery({
    enabled,
    queryKey: ['host-orders', path],
    queryFn: ({ signal }) =>
      localGatewayRequest<Catalog | { enabled: false }>(
        path,
        'GET',
        undefined,
        signal
      ),
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    gcTime: 0,
  })
  if (!enabled) return children
  if (catalog.data?.enabled === false) return children
  function renderOrder() {
    if (catalog.isPending) return <p role='status'>Checking your computers…</p>
    if (catalog.isError)
      return (
        <>
          <p role='alert'>
            Could not check your computers.{' '}
            <Button variant='outline' onClick={() => void catalog.refetch()}>
              Try again
            </Button>
          </p>
        </>
      )
    const acknowledge = (orderId: string, revision: string) =>
      localGatewayRequest(path, 'POST', {
        action: 'acknowledge',
        orderId,
        revision,
      })
    const data = catalog.data
    if (!data.enabled) return null
    const { actorId, grantRevision, source, computers, pending } = data
    if (!computers.length && !pending)
      return (
        <section className='space-y-3'>
          <h2>Arc Forge Host</h2>
          <p>
            No computer is ready. Check that Host is running and has enough
            space.
          </p>
          <Button onClick={() => void catalog.refetch()}>Check again</Button>
        </section>
      )
    return (
      <CreateAgent
        onDone={async (orderId, revision) => {
          await acknowledge(orderId, revision)
          await navigate({ to: '/agents' })
        }}
        accountId={account}
        actorId={actorId}
        grantRevision={grantRevision}
        source={source}
        name={pending?.name ?? name}
        onName={setName}
        offerId='local'
        eligible={[]}
        computers={computers}
        localOnly
        pending={pending}
        quote={(input) =>
          localGatewayRequest(path, 'POST', {
            action: 'quote',
            ...input,
            grantRevision,
            name,
          })
        }
        accept={async (orderId, revision) => {
          const result = await localGatewayRequest<
            Awaited<ReturnType<Form['accept']>>
          >(path, 'POST', {
            action: 'accept',
            orderId,
            revision,
          })
          return result
        }}
        status={async (orderId, revision) => {
          const result = await localGatewayRequest<
            Awaited<ReturnType<Form['status']>>
          >(path, 'POST', {
            action: 'status',
            orderId,
            revision,
          })
          if (result === 'expired-unaccepted' && pending) {
            setName(pending.name)
            await catalog.refetch({ throwOnError: true })
          }
          return result
        }}
      />
    )
  }
  return (
    <>
      {pairing && (
        <>
          <Button variant='outline' onClick={() => setPairing(false)}>
            {catalog.data?.enabled && catalog.data.pending
              ? 'Return to order'
              : 'Create a new Gateway'}
          </Button>
          {children}
        </>
      )}
      <div hidden={pairing} className='space-y-6'>
        {renderOrder()}
        <Button variant='link' onClick={() => setPairing(true)}>
          Connect an existing Gateway
        </Button>
      </div>
    </>
  )
}
