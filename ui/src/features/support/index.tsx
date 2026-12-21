import { useState } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { PanelLeft, MessagesSquare } from 'lucide-react'
import { useMe } from '@/lib/api'
import { since } from '@/lib/format'
import { matches } from '@/lib/search'
import { requestChannelLabel, type Ticket, useTickets } from '@/lib/support-api'
import { Input } from '@/components/ui/input'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Page, QueryView } from '@/components/page'
import { ClaimRequest } from './claim-request'
import { NewRequest } from './new-request'
import { RequestChannel, StateBadge, TicketBody } from './ticket'

const route = getRouteApi('/_authenticated/support')

export function Support() {
  const { account, ticket: requested } = route.useSearch()
  const ticket = account ? requested : undefined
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
  const [filter, setFilter] = useState<'All' | 'Open' | 'Resolved'>('Open')
  const [collapsed, setCollapsed] = useState(false)
  const [peek, setPeek] = useState(false)
  const compact = collapsed && !peek
  const close = () => void navigate({ search: { account }, replace: true })
  return (
    <Page title='Support'>
      <div className='relative flex min-h-96 overflow-hidden rounded-xl border bg-card md:h-[calc(100dvh-12rem)]'>
        <aside
          aria-label='Requests'
          onMouseEnter={() => setPeek(true)}
          onMouseLeave={() => setPeek(false)}
          className={`shrink-0 overflow-y-auto border-e bg-background p-3 ${ticket ? 'max-md:hidden' : 'max-md:w-full'} ${compact ? 'md:w-16' : 'md:w-80'} ${collapsed && peek ? 'md:absolute md:inset-y-0 md:z-10 md:shadow-lg' : ''}`}
        >
          <div className='flex items-center justify-between gap-2'>
            <button
              type='button'
              className='hidden rounded-md p-2 hover:bg-muted md:block'
              aria-label={
                collapsed ? 'Pin support sidebar' : 'Collapse support sidebar'
              }
              onClick={() => {
                setCollapsed(!collapsed)
                setPeek(false)
              }}
            >
              <PanelLeft size={18} />
            </button>
            <div className={compact ? 'md:hidden' : ''}>
              <NewRequest
                key={selected?.id}
                account={account ?? selected?.id}
              />
            </div>
          </div>
          <div className={compact ? 'md:hidden' : 'space-y-3 pt-3'}>
            {me.data?.supportClaims && selected && (
              <ClaimRequest
                key={selected.id}
                account={selected.id}
                accountName={selected.name}
                onClaim={(id) =>
                  void navigate({
                    search: { account: selected.id, ticket: id },
                  })
                }
              />
            )}
            <Input
              type='search'
              aria-label='Search requests'
              placeholder='Search requests...'
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <div className='flex gap-1 rounded-lg bg-muted p-1'>
              {(['All', 'Open', 'Resolved'] as const).map((value) => (
                <button
                  type='button'
                  className='flex-1 rounded-md py-2 text-sm aria-pressed:bg-background aria-pressed:shadow-sm'
                  key={value}
                  aria-pressed={value === filter}
                  onClick={() => setFilter(value)}
                >
                  {value}
                </button>
              ))}
            </div>
            <QueryView query={query} what='The support list'>
              {(tickets) => {
                const shown = tickets.filter(
                  (t) =>
                    (filter === 'All' ||
                      (t.state === 'closed') === (filter === 'Resolved')) &&
                    matches(
                      search,
                      t.title,
                      t.box ?? '',
                      t.openedName,
                      requestChannelLabel(t),
                      t.channel ?? ''
                    )
                )
                return shown.length ? (
                  <ul>
                    {shown.map((t) => (
                      <li key={t.id}>
                        <button
                          type='button'
                          aria-current={ticket === t.id ? 'true' : undefined}
                          className='w-full space-y-2 rounded-lg p-3 text-start hover:bg-muted aria-current:bg-muted'
                          onClick={() => open(t)}
                        >
                          <span className='line-clamp-2 block text-sm font-medium wrap-anywhere'>
                            {t.title}
                          </span>
                          <span className='flex flex-wrap items-center justify-between gap-1 text-xs text-muted-foreground'>
                            <StateBadge state={t.state} />
                            <span>
                              {since(t.updated)}
                              <RequestChannel
                                channel={t.channel}
                                source={t.source}
                              />
                            </span>
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p
                    role='status'
                    className='p-4 text-sm text-muted-foreground'
                  >
                    {search
                      ? 'No matching requests.'
                      : filter === 'Open'
                        ? 'No open requests'
                        : 'No requests to show.'}
                  </p>
                )
              }}
            </QueryView>
            {query.hasNextPage && (
              <button
                type='button'
                className='w-full rounded-lg border p-2 text-sm'
                disabled={query.isFetchingNextPage}
                onClick={() => void query.fetchNextPage()}
              >
                {query.isFetchingNextPage
                  ? 'Loading requests...'
                  : 'Show earlier requests'}
              </button>
            )}
          </div>
        </aside>
        <div
          className={`min-w-0 flex-1 overflow-auto ${collapsed && peek ? 'md:ms-16' : ''} ${!ticket ? 'hidden md:grid md:place-items-center' : ''}`}
        >
          {account && ticket ? (
            <TicketBody
              key={account + '/' + ticket}
              ticket={{ account, id: ticket }}
              staff={false}
              onClose={close}
            />
          ) : (
            <div className='space-y-3 p-6 text-center text-sm text-muted-foreground'>
              <MessagesSquare className='mx-auto size-8' />
              Select a request or start a new conversation.
            </div>
          )}
        </div>
      </div>
    </Page>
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
