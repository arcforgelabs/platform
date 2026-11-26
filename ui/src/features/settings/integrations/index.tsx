import { Blocks, Calendar, Mail, MessageSquare } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { soonProps } from '@/components/soon-context'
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
  const soon = soonProps(true)
  return (
    <ContentSection
      title='Integrations'
      tag={
        <span className='rounded-md bg-muted px-1.5 py-0.5 text-[11px] text-muted-foreground'>
          Coming soon
        </span>
      }
    >
      <SettingsCard>
        {ROWS.map((r) => (
          <div
            key={r.name}
            className='flex items-start gap-3 border-t px-5 py-4 first:border-t-0'
          >
            <span className='mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md border bg-muted/40'>
              <r.icon className='size-4 text-muted-foreground' />
            </span>
            <div className='min-w-0 flex-1'>
              <p className='text-sm font-medium text-strong'>{r.name}</p>
              <p className='text-sm text-muted-foreground'>{r.text}</p>
            </div>
            <span {...soon}>
              <Button size='sm' variant='outline' tabIndex={-1}>
                Connect
              </Button>
            </span>
          </div>
        ))}
      </SettingsCard>
    </ContentSection>
  )
}
