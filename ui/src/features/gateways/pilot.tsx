import { useContext, useEffect, useState, type ReactNode } from 'react'
import { useMe } from '@/lib/api'
import { InboxContext, type Targets } from '@/components/layout/pilot-context'
import { Page, QueryView } from '@/components/page'
import { Claws } from '@/features/claws'
import { CustomizePage } from '@/features/customize'
import { fetchCustomize } from '@/features/customize/client'
import { AgentPicker } from './agent-picker'
import { GatewayContext, type Picker } from './context'

type Snapshot = Omit<Picker, 'create' | 'resolve'> & {
  expiresAt: number
  targets?: Targets
  customize: boolean
}
const options = {
  cache: 'no-store',
  redirect: 'error',
  credentials: 'same-origin',
} as const

export function PilotShell({ children }: { children: ReactNode }) {
  const query = useMe()
  const me = query.data
  if (!me || query.error)
    return (
      <QueryView query={query} what='Account'>
        {() => null}
      </QueryView>
    )
  if (!me.pilotAccount) return children
  if (
    !me.uid ||
    me.accounts?.length !== 1 ||
    me.accounts[0].id !== me.pilotAccount
  )
    return null
  return (
    <Session
      key={JSON.stringify([me.uid, me.pilotAccount])}
      accountId={me.pilotAccount}
      actorId={me.uid}
    >
      {children}
    </Session>
  )
}

function Session({
  accountId,
  actorId,
  children,
}: {
  accountId: string
  actorId: string
  children: ReactNode
}) {
  const [snapshot, set] = useState<Snapshot | null>(null)
  const path = '/api/accounts/' + encodeURIComponent(accountId) + '/agents'
  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    let expiry: number
    async function refresh() {
      const response = await fetch(path, {
        ...options,
        signal: controller.signal,
      })
      if (!response.ok) {
        if (response.status < 500 && response.status !== 429) set(null)
        throw Error()
      }
      const next: Snapshot = await response.json()
      const remaining = next.expiresAt - Date.now()
      if (
        controller.signal.aborted ||
        next.accountId !== accountId ||
        next.actorId !== actorId ||
        !next.grantRevision ||
        !Number.isSafeInteger(next.expiresAt) ||
        remaining <= 0
      ) {
        if (!controller.signal.aborted) set(null)
        throw Error()
      }
      window.clearTimeout(expiry)
      set(next)
      expiry = window.setTimeout(
        () => set(null),
        Math.min(remaining, 2147483647)
      )
      timer = window.setTimeout(
        load,
        Math.min(60000, Math.max(1000, remaining * 0.8))
      )
    }
    function load() {
      void refresh().catch(() => {
        if (controller.signal.aborted) return
        timer = window.setTimeout(load, 15000)
      })
    }
    load()
    return () => {
      controller.abort()
      window.clearTimeout(expiry)
      window.clearTimeout(timer)
    }
  }, [accountId, actorId, path])
  const live = snapshot
  const value: Picker = {
    accountId,
    actorId,
    agents: live?.agents ?? [],
    grantRevision: live?.grantRevision ?? '',
    create: null,
    customize: live?.customize,
    async resolve(target, signal) {
      if (!live || live.expiresAt <= Date.now()) throw Error()
      const result = await fetch(path + '/resolve', {
        ...options,
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          target,
          actorId,
          grantRevision: live.grantRevision,
        }),
        signal,
      })
      if (!result.ok || signal.aborted || live.expiresAt <= Date.now())
        throw Error()
      const { href } = await result.json()
      if (live.expiresAt <= Date.now()) throw Error()
      return href
    },
  }
  return (
    <InboxContext.Provider
      value={
        live?.targets
          ? {
              accountId,
              recipient: actorId,
              grantRevision: live.grantRevision,
              expiresAt: live.expiresAt,
              targets: live.targets,
            }
          : null
      }
    >
      <GatewayContext.Provider value={value}>
        {children}
      </GatewayContext.Provider>
    </InboxContext.Provider>
  )
}

export function AgentsPage() {
  const data = useContext(GatewayContext)
  if (!data) return <Claws />
  return (
    <Page title='Agents'>
      <AgentPicker data={data} />
      {data.customize && (
        <Customize
          key={JSON.stringify([
            data.accountId,
            data.actorId,
            data.grantRevision,
            data.agents,
          ])}
          data={data}
        />
      )}
    </Page>
  )
}

function Customize({ data }: { data: Picker }) {
  const [selected, select] = useState('')
  const agent = data.agents.find((a, i) => String(i) === selected && a.canOpen)
  const picker = (
    <label>
      Customize an agent{' '}
      <select value={selected} onChange={(e) => select(e.target.value)}>
        <option value=''>Choose an agent</option>
        {data.agents.map(
          (a, i) =>
            a.canOpen && (
              <option key={i} value={i}>
                {a.label} · {a.upstreamAgentId} · {a.computerId}
              </option>
            )
        )}
      </select>
    </label>
  )
  return (
    <div className='mt-5'>
      {picker}
      {agent && <Details key={selected} data={data} agent={agent} />}
    </div>
  )
}

function Details({
  data,
  agent,
}: {
  data: Picker
  agent: Picker['agents'][number]
}) {
  const [page, set] = useState<Awaited<ReturnType<typeof fetchCustomize>>>(null)
  const { actorId, accountId, grantRevision } = data
  const { computerId, gatewayId, generation, agentId, upstreamAgentId } = agent
  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    void fetchCustomize(
      {
        accountId,
        actorId,
        grantRevision,
        target: {
          scope: 'agent',
          computerId,
          gatewayId,
          generation,
          agentId,
          upstreamAgentId,
        },
      },
      controller.signal
    )
      .then((result) => {
        if (
          controller.signal.aborted ||
          !result ||
          result.expiresAt <= Date.now()
        )
          return
        set(result)
        timer = window.setTimeout(
          () => {
            controller.abort()
            set(null)
          },
          Math.min(result.expiresAt - Date.now(), 2147483647)
        )
      })
      .catch(() => {})
    return () => {
      controller.abort()
      window.clearTimeout(timer)
    }
  }, [
    accountId,
    actorId,
    grantRevision,
    computerId,
    gatewayId,
    generation,
    agentId,
    upstreamAgentId,
  ])
  return page ? (
    <CustomizePage
      {...page}
      agentLabel={agent.label}
      computerLabel={computerId}
      picker={null}
    />
  ) : null
}
