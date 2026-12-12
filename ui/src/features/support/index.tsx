import { useState } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { useMe } from '@/lib/api'
import { since } from '@/lib/format'
import { matches } from '@/lib/search'
import { requestChannelLabel, type Ticket, useTickets } from '@/lib/support-api'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { EmptyState } from '@/components/empty-state'
import { More } from '@/components/more'
import { Page, QueryView } from '@/components/page'
import { ClaimRequest } from './claim-request'
import { NewRequest } from './new-request'
import { RequestChannel, StateBadge, TicketSheet } from './ticket'

const route = getRouteApi('/_authenticated/support')

export function Support() {
  const { account, ticket } = route.useSearch()
  const navigate = route.useNavigate()
  const query = useTickets(account)
  const me = useMe()
  const selected = account
    ? me.data?.accounts?.find((entry) => entry.id === account)
    : me.data?.accounts?.[0]
  const [search, setSearch] = useState('')
  const open = (t: Ticket) => {
    void navigate({ search: { account: t.account, ticket: t.id } })
  }
  return (
    <Page title='Support'>
      <CollectionToolbar
        search={search}
        onSearch={setSearch}
        label='Search requests'
        action={<NewRequest account={account} />}
      >
        {me.data?.supportClaims && selected && (
          <ClaimRequest
            key={selected.id}
            account={selected.id}
            accountName={selected.name}
            onClaim={(id) =>
              void navigate({ search: { account: selected.id, ticket: id } })
            }
          />
        )}
      </CollectionToolbar>
      <QueryView query={query} what='The support list'>
        {(tickets) => (
          <SupportView tickets={tickets} search={search} onOpen={open} />
        )}
      </QueryView>
      <TicketSheet
        ticket={account && ticket ? { account, id: ticket } : null}
        onClose={() => void navigate({ search: { account }, replace: true })}
      />
    </Page>
  )
}

// Open tickets first, one row each. A tap opens the ticket in a sheet.
// Closed tickets stay behind "Closed".
function SupportView({
  tickets,
  search,
  onOpen,
}: {
  tickets: Ticket[]
  search: string
  onOpen: (t: Ticket) => void
}) {
  const found = tickets.filter((t) =>
    matches(
      search,
      t.title,
      t.box ?? '',
      t.openedName,
      requestChannelLabel(t),
      t.channel ?? ''
    )
  )
  const open = found.filter((t) => t.state !== 'closed')
  const closed = found.filter((t) => t.state === 'closed')

  if (search.trim() && found.length === 0) return <NoMatch search={search} />
  return (
    <div className='space-y-6'>
      {open.length === 0 ? (
        <EmptyState item='mug' title='No open requests'>
          Use New request, or ask your agent to open one.
        </EmptyState>
      ) : (
        <TicketTable tickets={open} onOpen={onOpen} />
      )}
      {closed.length > 0 && (
        <More label={`Closed (${closed.length})`}>
          <TicketTable tickets={closed} onOpen={onOpen} />
        </More>
      )}
    </div>
  )
}

export function TicketTable({
  tickets,
  onOpen,
  staff = false,
}: {
  tickets: Ticket[]
  onOpen: (t: Ticket) => void
  staff?: boolean
}) {
  return (
    <div className='rounded-lg border bg-card'>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className='ps-4'>Request</TableHead>
            <TableHead className='max-sm:hidden'>
              {staff ? 'Account' : 'Agent'}
            </TableHead>
            <TableHead className='max-sm:hidden'>Updated</TableHead>
            <TableHead className='pe-4 text-end'>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {tickets.map((t) => {
            const where = staff ? t.account : (t.box ?? 'Account')
            return (
              <TableRow key={t.id}>
                <TableCell className='ps-4'>
                  <button
                    type='button'
                    onClick={() => onOpen(t)}
                    className='min-h-11 cursor-pointer rounded-sm text-start font-medium whitespace-normal outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'
                  >
                    <span className='block'>{t.title}</span>
                    <span className='block text-xs font-normal text-muted-foreground'>
                      {t.openedName}
                      <RequestChannel channel={t.channel} source={t.source} />
                      <span className='sm:hidden'>
                        {' '}
                        · {where} · {since(t.updated)}
                      </span>
                    </span>
                  </button>
                </TableCell>
                <TableCell className='text-muted-foreground max-sm:hidden'>
                  {where}
                </TableCell>
                <TableCell className='text-muted-foreground max-sm:hidden'>
                  {since(t.updated)}
                </TableCell>
                <TableCell className='pe-4 text-end'>
                  <StateBadge state={t.state} staff={staff} />
                </TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
