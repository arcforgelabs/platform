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
import { type Claw, demo, getJson, useMe } from '@/lib/api'
import { type ClawBackups } from '@/lib/console-api'
import { demoBackups } from '@/lib/demo-data'
import { cn } from '@/lib/utils'
import { Input } from '@/components/ui/input'
import { SoonLabel } from '@/components/future-action'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { QueryView } from '@/components/page'
import { OrganisationPicker } from '@/features/team/organisation'
import { GatewayContext, type Picker } from './context'

type Machine = NonNullable<Picker['machines']>[number]
type Device = { id: string; name: string; group: string } & (
  { machine: Machine } | { record: ClawBackups }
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
            backupOnly={false}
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
              <BackupInventory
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
function BackupInventory({
  viewer,
  account,
}: {
  viewer: string
  account: string
}) {
  // Backup rows carry no account. Only show an unambiguous, authorised match.
  const query = useQuery({
    queryKey: ['systems-backups', viewer, account],
    gcTime: 0,
    queryFn: async () => {
      if (demo) return demoBackups
      const [{ claws }, rows] = await Promise.all([
        getJson<{ claws: Claw[] }>('/api/me/claws'),
        getJson<ClawBackups[]>('/api/backups'),
      ])
      const scope = new Map<string, string | undefined>()
      for (const claw of claws)
        scope.set(claw.name, scope.has(claw.name) ? undefined : claw.account)
      return rows.filter((row) => scope.get(row.claw) === account)
    },
  })
  return (
    <QueryView query={query} what='Backup records'>
      {(rows) => (
        <Inventory
          backupOnly
          devices={rows.map((record) => ({
            id: record.claw,
            name: record.label,
            group: 'Backup records',
            record,
          }))}
        />
      )}
    </QueryView>
  )
}

function Inventory({
  devices,
  backupOnly,
}: {
  devices: Device[]
  backupOnly: boolean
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
        {!backupOnly && (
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
            placeholder={backupOnly ? 'Find a backup record' : 'Find a device'}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className='max-h-44 overflow-y-auto md:max-h-[calc(100svh-10rem)]'>
          {['Gateways', 'Paired nodes', 'Backup records'].map((group) => {
            const list = filtered.filter((d) => d.group === group)
            if (!list.length) return null
            const Icon =
              group === 'Gateways'
                ? Server
                : group === 'Paired nodes'
                  ? Monitor
                  : DatabaseBackup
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
        {backupOnly && (
          <p className='text-sm text-muted-foreground'>
            Only backup records are shown. Other devices may be connected.
          </p>
        )}
        {!current ? (
          <p role='status'>
            {devices.length
              ? 'No matches for this search.'
              : backupOnly
                ? 'No backup records are visible to you.'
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
                    : 'Backup record'}
                </p>
              </div>
              {!backupOnly && (
                <div className='flex items-center gap-2 text-sm text-muted-foreground'>
                  Resource history <SoonLabel />
                </div>
              )}
            </div>
            {'machine' in current ? (
              <MachineDetails machine={current.machine} />
            ) : (
              <BackupDetails record={current.record} />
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
function BackupDetails({ record }: { record: ClawBackups }) {
  return (
    <>
      <dl className='grid gap-3 sm:grid-cols-3'>
        <Metric
          title='Backups'
          icon={DatabaseBackup}
          value={record.state === 'on' ? 'On' : 'Off'}
        />
        <Metric
          title='Schedule'
          icon={Server}
          value={record.state === 'on' ? record.every || 'Unavailable' : 'Off'}
        />
        <Metric
          title='Retention'
          icon={HardDrive}
          value={record.keeps || 'Unavailable'}
        />
      </dl>
      <div className='flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card p-4 text-sm'>
        <span>Recovery points · {record.points.length}</span>
        <Link
          className='font-medium text-primary hover:underline'
          to='/agents'
          search={{ backup: record.claw }}
        >
          View backups →
        </Link>
      </div>
    </>
  )
}
