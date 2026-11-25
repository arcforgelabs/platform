import { useState } from 'react'
import {
  type Ticket,
  type TicketState,
  useStaffTickets,
} from '@/lib/support-api'
import { Button } from '@/components/ui/button'
import { QueryView } from '@/components/page'
import { TicketTable } from '@/features/support'
import { TicketSheet } from '@/features/support/ticket'

const filters: { value: TicketState | 'all'; label: string }[] = [
  { value: 'open', label: 'Needs us' },
  { value: 'waiting', label: 'With customer' },
  { value: 'closed', label: 'Closed' },
  { value: 'all', label: 'All' },
]

// Staff (Admin or Support): every account's support tickets. Open one to
// answer it; the customer sees the reply on their Support page.
export function StaffTickets() {
  const [state, setState] = useState<TicketState | 'all'>('open')
  const [shown, setShown] = useState<Ticket | null>(null)
  const list = useStaffTickets(state)
  return (
    <section className='space-y-2'>
      <h2 className='text-lg font-semibold'>Support tickets</h2>
      <div className='flex flex-wrap gap-2'>
        {filters.map((f) => (
          <Button
            key={f.value}
            size='sm'
            variant={state === f.value ? 'default' : 'outline'}
            aria-pressed={state === f.value}
            onClick={() => setState(f.value)}
          >
            {f.label}
          </Button>
        ))}
      </div>
      <QueryView query={list} what='The ticket list'>
        {(tickets) =>
          tickets.length === 0 ? (
            <p className='text-sm text-muted-foreground'>No tickets here.</p>
          ) : (
            <TicketTable tickets={tickets} onOpen={setShown} staff />
          )
        }
      </QueryView>
      <TicketSheet ticket={shown} staff onClose={() => setShown(null)} />
    </section>
  )
}
