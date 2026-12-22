import { useContext, useState } from 'react'
import { Link } from '@tanstack/react-router'
import {
  Server,
  Plug,
  Sparkles,
  WandSparkles,
  LayoutTemplate,
  Settings2,
} from 'lucide-react'
import { useBackups } from '@/lib/console-api'
import { Input } from '@/components/ui/input'
import { SoonLabel } from '@/components/future-action'
import { Page, QueryView } from '@/components/page'
import { GatewayContext } from './context'
import { Customize } from './pilot'
import { Systems } from './systems'

export function SystemsWorkspace() {
  const data = useContext(GatewayContext)
  return (
    <Page title='Systems'>
      {data?.denied || data?.unavailable ? (
        <p role='status'>System information is unavailable.</p>
      ) : data?.machines ? (
        <Systems rows={data.machines} open={null} />
      ) : data ? (
        <p role='status'>No system details available.</p>
      ) : (
        <ManagedSystems />
      )}
    </Page>
  )
}
function ManagedSystems() {
  const query = useBackups()
  const [search, setSearch] = useState('')
  return (
    <QueryView query={query} what='Computers'>
      {(rows) => {
        const filtered = rows.filter((b) =>
          b.label.toLowerCase().includes(search.toLowerCase().trim())
        )
        return (
          <div className='space-y-5'>
            <div className='flex flex-wrap items-center justify-between gap-4'>
              <Input
                className='max-w-sm'
                type='search'
                placeholder='Search computers'
                aria-label='Search computers'
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <div className='flex items-center gap-2 text-sm text-muted-foreground'>
                Resource history <SoonLabel />
              </div>
            </div>
            <h2 className='font-medium'>
              Managed computers · {filtered.length}
            </h2>
            {!filtered.length && (
              <p className='text-sm text-muted-foreground'>
                {search
                  ? 'No matching computers.'
                  : 'No managed computers available.'}
              </p>
            )}
            <div className='grid gap-4 md:grid-cols-2'>
              {filtered.map((b) => (
                <article key={b.claw} className='rounded-xl border bg-card p-5'>
                  <h3 className='flex items-center gap-3 font-medium'>
                    <Server className='size-5 text-primary' />
                    {b.label}
                  </h3>
                  <div className='mt-5 flex flex-wrap items-center justify-between gap-2 border-t pt-4 text-sm'>
                    <span className='text-muted-foreground'>
                      Backups {b.state === 'on' ? 'on' : 'off'}
                    </span>
                    <Link
                      className='hover:underline'
                      to='/agents'
                      search={{ backup: b.claw }}
                    >
                      View backups →
                    </Link>
                  </div>
                </article>
              ))}
            </div>
          </div>
        )
      }}
    </QueryView>
  )
}
const areas = [
  ['Plugins', Plug, 'Connect tools and services.'],
  ['Skills', Sparkles, 'Choose what your agent can do.'],
  ['Skill workshop', WandSparkles, 'Create and test skills.'],
  ['Templates', LayoutTemplate, 'Start from a saved setup.'],
  ['Agent settings', Settings2, 'Edit the profile and behaviour.'],
] as const
export function CustomizeWorkspace() {
  const data = useContext(GatewayContext)
  return (
    <Page title='Customize'>
      {data?.denied || data?.unavailable ? (
        <p role='status'>Agent settings are unavailable.</p>
      ) : data?.customize ? (
        data.agents.some((a) => a.canOpen) ? (
          <Customize
            key={JSON.stringify([
              data.accountId,
              data.actorId,
              data.grantRevision,
              data.agents,
            ])}
            data={data}
          />
        ) : (
          <p>No agents available to customize.</p>
        )
      ) : (
        <section>
          <div className='mb-5 flex flex-wrap items-center gap-3'>
            <h2 className='font-medium'>Agent customization</h2>
            <SoonLabel prominent />
          </div>
          <div className='grid gap-3 sm:grid-cols-2 lg:grid-cols-3'>
            {areas.map(([label, Icon, text]) => (
              <div key={label} className='rounded-xl border bg-card p-5'>
                <Icon className='mb-5 size-5 text-primary' />
                <h3 className='font-medium'>{label}</h3>
                <p className='mt-1 text-sm text-muted-foreground'>{text}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </Page>
  )
}
