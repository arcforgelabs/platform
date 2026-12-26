import { useContext } from 'react'
import { useSearch } from '@tanstack/react-router'
import { consolePreview } from '@/lib/console-preview'
import { Page } from '@/components/page'
import { InventoryWorkspace } from '../customize/inventory-workspace'
import {
  CustomizeAgentMenu,
  LocalCustomize,
} from '../customize/local-workspace'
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
    return <TemplateBrowser picker={<CustomizeAgentMenu />} />
  if (consolePreview && !data?.denied && !data?.unavailable)
    return <LocalCustomize />
  // Templates and settings keep the draft tools until publishing is proven.
  if (
    data?.customize &&
    !data.denied &&
    !data.unavailable &&
    section !== 'templates' &&
    section !== 'settings'
  )
    return <InventoryWorkspace />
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
        <p>Agent customization is unavailable for this account.</p>
      )}
    </Page>
  )
}
