import { useContext, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { getRouteApi, Link } from '@tanstack/react-router'
import {
  Cpu,
  HardDrive,
  MemoryStick,
  Monitor,
  Search,
  Server,
  DatabaseBackup,
} from 'lucide-react'
import { ApiError, getJson, useMe } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Input } from '@/components/ui/input'
import { SoonLabel } from '@/components/future-action'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { QueryView } from '@/components/page'
import { OrganisationPicker } from '@/features/team/organisation'
import { GatewayContext, type Picker } from './context'

type Machine = NonNullable<Picker['machines']>[number]
type Computer = {
  computerId: string
  label: string
  backupClawId: string | null
  capabilities: { resourceHistory: false; desktop: false }
  history: null
  desktop: null
}
type Device = { id: string; name: string; group: string } & (
  { machine: Machine } | { record: Computer }
)

export function SystemsWorkspace() {
  const data = useContext(GatewayContext)
  return (
    <>
      <Header title='Systems' />
      <Main fluid>
        {!data ? (
          <ManagedInventory />
        ) : data.denied || data.unavailable || !data.machines ? (
          <div className='mx-auto max-w-5xl'>
            <h1 className='text-xl max-md:sr-only'>Systems</h1>
            <p role='status' className='mt-4 text-muted-foreground'>
              System information is unavailable.
            </p>
          </div>
        ) : (
          <Inventory
            key={JSON.stringify([
              data.accountId,
              data.actorId,
              data.grantRevision,
            ])}
            managed={false}
            devices={data.machines.map((machine) => ({
              id: JSON.stringify(machine.target),
              name: machine.target.nodeId ?? machine.target.computerId,
              group: machine.target.nodeId ? 'Paired nodes' : 'Gateways',
              machine,
            }))}
          />
        )}
      </Main>
    </>
  )
}

const route = getRouteApi('/_authenticated/systems')
function ManagedInventory() {
  const me = useMe()
  const { account } = route.useSearch()
  const navigate = route.useNavigate()
  return (
    <QueryView query={me} what='Organisations'>
      {(viewer) => {
        const accounts = viewer.accounts ?? []
        const active =
          account === undefined && accounts.length === 1
            ? accounts[0]
            : accounts.find((a) => a.id === account)
        return (
          <div className='space-y-4'>
            <div className='flex flex-wrap items-center gap-2'>
              <h1 className='text-xl max-md:sr-only'>Systems</h1>
              <OrganisationPicker
                accounts={accounts}
                active={active}
                onChange={(id) => void navigate({ search: { account: id } })}
              />
            </div>
            {!accounts.length ? (
              <p role='status'>No organisation is available.</p>
            ) : !active ? (
              <p role='status'>
                {account === undefined
                  ? 'Select an organisation to view its systems.'
                  : 'This organisation is unavailable. Select another organisation.'}
              </p>
            ) : (
              <AccountInventory
                key={JSON.stringify([viewer.uid ?? viewer.email, active.id])}
                viewer={viewer.uid ?? viewer.email}
                account={active.id}
              />
            )}
          </div>
        )
      }}
    </QueryView>
  )
}
function AccountInventory({
  viewer,
  account,
}: {
  viewer: string
  account: string
}) {
  const query = useQuery({
    queryKey: ['systems', viewer, account],
    gcTime: 0,
    retry: false,
    refetchInterval: 60000,
    queryFn: async () => {
      const response = await getJson<{
        accountId: string
        computers: Computer[]
      }>('/api/accounts/' + encodeURIComponent(account) + '/systems')
      if (response.accountId !== account || !Array.isArray(response.computers))
        throw Error('Invalid inventory')
      return response.computers
    },
  })
  if (query.error) {
    const restricted =
      query.error instanceof ApiError && [403, 404].includes(query.error.status)
    return (
      <p role='alert'>
        {restricted
          ? 'Systems are unavailable for this organisation.'
          : 'The computer list could not be loaded.'}{' '}
        {!restricted && (
          <button className='underline' onClick={() => void query.refetch()}>
            Try again
          </button>
        )}
      </p>
    )
  }
  return (
    <QueryView query={query} what='Computers'>
      {(rows) => (
        <Inventory
          managed
          devices={rows.map((record) => ({
            id: record.computerId,
            name: record.label,
            group: 'Managed computers',
            record,
          }))}
        />
      )}
    </QueryView>
  )
}

function Inventory({
  devices,
  managed,
}: {
  devices: Device[]
  managed: boolean
}) {
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<string>()
  const filtered = devices.filter((d) =>
    d.name.toLowerCase().includes(search.trim().toLowerCase())
  )
  const current = filtered.find((d) => d.id === selected) ?? filtered[0]
  return (
    <div className='grid min-w-0 gap-5 md:grid-cols-[14rem_minmax(0,1fr)]'>
      <aside className='min-w-0 md:min-h-[calc(100svh-4rem)] md:border-e md:pe-4'>
        {!managed && (
          <h1 className='mb-4 text-lg font-semibold text-strong max-md:sr-only'>
            Systems
          </h1>
        )}
        <div className='relative'>
          <Search className='pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground' />
          <Input
            type='search'
            className='ps-9'
            aria-label='Search systems'
            placeholder='Find a device'
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className='max-h-44 overflow-y-auto md:max-h-[calc(100svh-10rem)]'>
          {['Gateways', 'Paired nodes', 'Managed computers'].map((group) => {
            const list = filtered.filter((d) => d.group === group)
            if (!list.length) return null
            const Icon =
              group === 'Gateways'
                ? Server
                : group === 'Paired nodes'
                  ? Monitor
                  : Server
            return (
              <section key={group}>
                <h2 className='mt-5 mb-1 flex justify-between px-2 text-xs font-medium text-muted-foreground'>
                  {group}
                  <span>{list.length}</span>
                </h2>
                {list.map((d) => (
                  <button
                    type='button'
                    key={d.id}
                    aria-pressed={d === current}
                    onClick={() => setSelected(d.id)}
                    className={cn(
                      'flex w-full items-center gap-2 rounded-md px-2 py-2 text-start text-sm hover:bg-accent focus-visible:ring-2 focus-visible:ring-inset',
                      d === current && 'bg-accent font-medium text-strong'
                    )}
                  >
                    <Icon
                      className={cn(
                        'size-4 shrink-0',
                        d === current ? 'text-primary' : 'text-muted-foreground'
                      )}
                    />
                    <span className='truncate'>{d.name}</span>
                  </button>
                ))}
              </section>
            )
          })}
        </div>
      </aside>
      <section className='mx-auto w-full max-w-5xl min-w-0 space-y-5 [overflow-wrap:anywhere]'>
        {!current ? (
          <p role='status'>
            {devices.length
              ? 'No matches for this search.'
              : 'No devices are visible to you.'}
          </p>
        ) : (
          <>
            <div className='flex flex-wrap items-center justify-between gap-3'>
              <div className='min-w-0'>
                <h2 className='text-xl font-medium text-strong'>
                  {current.name}
                </h2>
                <p className='mt-1 text-sm text-muted-foreground'>
                  {'machine' in current
                    ? current.machine.target.nodeId
                      ? 'Paired with ' + current.machine.target.computerId
                      : 'Gateway'
                    : 'Managed computer'}
                </p>
              </div>
              {!managed && (
                <div className='flex items-center gap-2 text-sm text-muted-foreground'>
                  Resource history <SoonLabel />
                </div>
              )}
            </div>
            {'machine' in current ? (
              <MachineDetails machine={current.machine} />
            ) : (
              <ComputerDetails record={current.record} />
            )}
          </>
        )}
      </section>
    </div>
  )
}

function Metric({
  title,
  value,
  icon: Icon,
}: {
  title: string
  value: string
  icon: typeof Cpu
}) {
  return (
    <div className='min-w-0 rounded-xl border bg-card p-4'>
      <dt className='flex items-center gap-2 text-sm text-muted-foreground'>
        <Icon className='size-4' />
        {title}
      </dt>
      <dd className='mt-3 text-lg font-medium tabular-nums'>{value}</dd>
    </div>
  )
}
function MachineDetails({ machine }: { machine: Machine }) {
  const { metrics, agents, backup } = machine
  const bytes = (n: number | null) =>
    n == null ? 'Unavailable' : (n / 1024 ** 3).toFixed(1) + ' GiB'
  return (
    <>
      {metrics ? (
        <dl className='grid gap-3 sm:grid-cols-3'>
          <Metric
            title='CPU'
            icon={Cpu}
            value={
              metrics.cpuPercent == null
                ? 'Unavailable'
                : metrics.cpuPercent + '%'
            }
          />
          <Metric
            title='Memory'
            icon={MemoryStick}
            value={bytes(metrics.memoryBytes)}
          />
          <Metric
            title='Storage'
            icon={HardDrive}
            value={bytes(metrics.storageBytes)}
          />
        </dl>
      ) : (
        <p className='text-sm text-muted-foreground'>
          Resource measurements are unavailable.
        </p>
      )}
      {!!agents.length && (
        <section className='rounded-xl border bg-card'>
          <h3 className='px-4 py-3 text-sm font-medium'>
            Agents on this computer
          </h3>
          {agents.map((a) => (
            <div className='border-t px-4 py-3 text-sm' key={a.agentId}>
              {a.upstreamAgentId}
            </div>
          ))}
        </section>
      )}
      {backup && (
        <section className='space-y-2 rounded-xl border bg-card p-4 text-sm'>
          <h3 className='font-medium'>Backups</h3>
          <p>
            Last successful backup ·{' '}
            {backup.lastSuccess == null
              ? 'Unknown'
              : new Date(backup.lastSuccess).toLocaleString()}
          </p>
          <p>
            Retention ·{' '}
            {backup.retentionDays == null
              ? 'Unknown'
              : backup.retentionDays + ' days'}
          </p>
        </section>
      )}
    </>
  )
}
function ComputerDetails({ record }: { record: Computer }) {
  return (
    <section className='divide-y rounded-xl border bg-card text-sm'>
      <div className='flex items-center justify-between gap-3 p-4'>
        <span className='text-muted-foreground'>Computer ID</span>
        <code>{record.computerId}</code>
      </div>
      {record.backupClawId && (
        <div className='flex flex-wrap items-center justify-between gap-3 p-4'>
          <span className='inline-flex items-center gap-2'>
            <DatabaseBackup className='size-4 text-muted-foreground' />
            Backups
          </span>
          <Link
            className='font-medium text-primary hover:underline'
            to='/agents'
            search={{ backup: record.backupClawId }}
          >
            View backups →
          </Link>
        </div>
      )}
      <div className='flex items-center justify-between gap-3 p-4'>
        <span>Resource history</span>
        <SoonLabel />
      </div>
    </section>
  )
}
