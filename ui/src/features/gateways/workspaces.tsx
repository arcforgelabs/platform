import { useContext } from 'react'
import {
  Plug,
  Sparkles,
  WandSparkles,
  LayoutTemplate,
  Settings2,
} from 'lucide-react'
import { SoonLabel } from '@/components/future-action'
import { Page } from '@/components/page'
import { GatewayContext } from './context'
import { Customize } from './pilot'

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
