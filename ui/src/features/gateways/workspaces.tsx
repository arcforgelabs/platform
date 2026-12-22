import { useContext } from 'react'
import { Link, useSearch } from '@tanstack/react-router'
import { consolePreview } from '@/lib/console-preview'
import { Page } from '@/components/page'
import { TemplateBrowser } from '../customize/template-browser'
import { GatewayContext } from './context'
import { Customize } from './pilot'

export function CustomizeWorkspace() {
  const { section } = useSearch({ from: '/_authenticated/customize' })
  const data = useContext(GatewayContext)
  if (
    consolePreview &&
    section === 'templates' &&
    !data?.denied &&
    !data?.unavailable
  )
    return <TemplateBrowser />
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
      ) : consolePreview ? (
        <Link
          to='/customize'
          search={{ section: 'templates' }}
          className='block rounded-xl border bg-card p-5 hover:border-primary'
        >
          <h2 className='font-medium'>Templates &rarr;</h2>
          <p className='mt-1 text-sm text-muted-foreground'>
            Browse OpenClaw agent templates.
          </p>
        </Link>
      ) : (
        <p>Agent customization is unavailable for this account.</p>
      )}
    </Page>
  )
}
