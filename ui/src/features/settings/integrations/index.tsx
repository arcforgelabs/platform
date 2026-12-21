import { Blocks, Calendar, Mail, MessageSquare } from 'lucide-react'
import { FutureAction } from '@/components/future-action'
import { ContentSection, SettingsCard } from '../components/content-section'

// Integrations sit in Settings, as the Blacksmith console (Samuel, 25 Nov
// 2026). None is connectable from the console yet: each row shows what it
// will do, and its button is faded and inert.
const ROWS = [
  {
    icon: Blocks,
    name: 'HubSpot',
    text: 'Let your agents read and update contacts, deals and tasks.',
  },
  {
    icon: MessageSquare,
    name: 'Slack workspace',
    text: 'Talk to your agents from Slack channels and direct messages.',
  },
  {
    icon: Mail,
    name: 'Email',
    text: 'Give your agents an address that people can write to.',
  },
  {
    icon: Calendar,
    name: 'Calendar',
    text: 'Let your agents see free time and book meetings.',
  },
]

export function SettingsIntegrations() {
  return (
    <ContentSection title='Integrations'>
      <SettingsCard>
        {ROWS.map((r) => (
          <div
            key={r.name}
            className='flex flex-wrap items-start gap-3 border-t px-5 py-4 first:border-t-0'
          >
            <span className='mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md border bg-muted/40'>
              <r.icon className='size-4 text-muted-foreground' />
            </span>
            <div className='min-w-40 flex-1'>
              <p className='text-sm font-medium text-strong'>{r.name}</p>
              <p className='text-sm text-muted-foreground'>{r.text}</p>
            </div>
            <FutureAction>{`Connect ${r.name}`}</FutureAction>
          </div>
        ))}
      </SettingsCard>
    </ContentSection>
  )
}
