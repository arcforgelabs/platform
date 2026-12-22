import { useRef, useState } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { PanelRight, MessagesSquare, Search } from 'lucide-react'
import { useMe } from '@/lib/api'
import { since } from '@/lib/format'
import { matches } from '@/lib/search'
import {
  requestChannelLabel,
  type Ticket,
  useTicket,
  useTickets,
} from '@/lib/support-api'
import { usePhoneHeader } from '@/hooks/use-mobile'
import { Input } from '@/components/ui/input'
import { useSidebar } from '@/components/ui/sidebar'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Header } from '@/components/layout/header'
import { Main } from '@/components/layout/main'
import { useSectionHeading } from '@/components/layout/section-panel'
import { useOrganisation } from '@/components/layout/use-organisation'
import { QueryView } from '@/components/page'
import { ClaimRequest } from './claim-request'
import { NewRequest } from './new-request'
import { isUnread, useReadState } from './read-state'
import { RequestChannel, StateBadge, TicketBody } from './ticket'

const route = getRouteApi('/_authenticated/support')

export function Support() {
  const { requested: account, active } = useOrganisation()
  return <SupportWorkspace key={active?.id ?? account} account={account} />
}
export function Requests({
  account,
  ticket,
  onSelect,
}: {
  account: string
  ticket?: string
  onSelect?: () => void
}) {
  const navigate = route.useNavigate()
  const query = useTickets(account)
  const me = useMe()
  const selected = me.data?.accounts?.find((entry) => entry.id === account)
  const [search, setSearch] = useState('')
  const open = (t: Ticket) => {
    void navigate({
      to: '/support',
      search: { account: t.account, ticket: t.id },
    })
  }
  const [filter, setFilter] = useState<'All' | 'Open' | 'Resolved'>('Open')
  return (
    <div className='space-y-3 pt-3'>
      {me.data?.supportClaims && selected && (
        <ClaimRequest
          key={selected.id}
          account={selected.id}
          accountName={selected.name}
          onClaim={(id) => {
            onSelect?.()
            void navigate({ to: '/support', search: { account, ticket: id } })
          }}
        />
      )}
      <div className='relative'>
        <Search className='absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground' />
        <Input
          className='ps-9 shadow-none'
          type='search'
          aria-label='Search requests'
          placeholder='Search requests...'
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>
      <div className='flex gap-1 rounded-lg bg-background p-1'>
        {(['All', 'Open', 'Resolved'] as const).map((value) => (
          <button
            type='button'
            className='flex-1 rounded-md py-1 text-xs aria-pressed:bg-muted aria-pressed:shadow-sm'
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
                t.latest?.body ?? '',
                t.box ?? '',
                t.openedName,
                requestChannelLabel(t),
                t.channel ?? ''
              )
          )
          return shown.length ? (
            <ul>
              {shown.map((t) => (
                <ConversationRow
                  key={t.id}
                  t={t}
                  selected={ticket === t.id}
                  open={() => {
                    onSelect?.()
                    open(t)
                  }}
                />
              ))}
            </ul>
          ) : (
            <p role='status' className='p-4 text-sm text-muted-foreground'>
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
  )
}
function ConversationRow({
  t,
  selected,
  open,
}: {
  t: Ticket
  selected: boolean
  open: (ticket: Ticket) => void
}) {
  const unread = isUnread(t)
  const { markRead } = useReadState(selected ? t : undefined)
  return (
    <li>
      <button
        type='button'
        aria-current={selected ? 'true' : undefined}
        className='w-full space-y-1.5 rounded-lg px-3 py-2.5 text-start transition-colors hover:bg-muted aria-[current=true]:bg-foreground/[0.08] aria-[current=true]:inset-ring aria-[current=true]:inset-ring-foreground/10'
        onClick={() => {
          if (selected && unread) markRead()
          open(t)
        }}
      >
        <span className='flex items-start justify-between gap-2'>
          <span className='line-clamp-2 text-sm font-medium wrap-anywhere'>
            {t.title}
          </span>
          <time
            className='mt-0.5 shrink-0 text-xs text-muted-foreground'
            dateTime={t.updated}
            title={new Date(t.updated).toLocaleString()}
          >
            {since(t.updated)}
          </time>
        </span>
        <span className='flex items-center gap-2 text-xs text-muted-foreground'>
          {unread && (
            <span className='size-1.5 shrink-0 rounded-full bg-primary'>
              <span className='sr-only'>Unread</span>
            </span>
          )}
          <span className='truncate'>{t.latest?.body}</span>
        </span>
      </button>
    </li>
  )
}
function SupportWorkspace({ account }: { account?: string }) {
  const { ticket: requested } = route.useSearch()
  const ticket = account ? requested : undefined
  const navigate = route.useNavigate()
  const phone = usePhoneHeader()
  const { isMobile } = useSidebar()
  const selected = useOrganisation().active
  const thread = useTicket(account && ticket ? { account, id: ticket } : null)
  const current = thread.isError ? undefined : thread.data?.ticket
  const subject =
    current && current.account === account && current.id === ticket
      ? current.title
      : undefined
  const heading = useSectionHeading('Support')
  const newRequest = (
    <NewRequest key={selected?.id} account={account ?? selected?.id} />
  )
  const [actions, setActions] = useState<HTMLDivElement | null>(null)
  const [details, setDetails] = useState(true)
  const restoreToggleFocus = useRef(false)
  const toggle = (
    <button
      type='button'
      aria-label='Request details'
      aria-expanded={details}
      ref={(button) => {
        if (button && restoreToggleFocus.current) {
          restoreToggleFocus.current = false
          button.focus({ preventScroll: true })
        }
      }}
      onClick={(event) => {
        restoreToggleFocus.current =
          event.currentTarget.matches(':focus-visible')
        setDetails(!details)
      }}
      className='hidden rounded-md p-2 text-muted-foreground hover:bg-muted @min-[600px]/content:block'
    >
      <PanelRight size={18} />
    </button>
  )
  const close = () => void navigate({ search: { account }, replace: true })
  return (
    <div className='flex min-h-0 flex-1'>
      <div className='flex min-w-0 flex-1 flex-col'>
        <div
          className={
            phone
              ? 'relative shrink-0'
              : 'flex min-h-11 shrink-0 items-center justify-between gap-2 ps-4 pe-2'
          }
        >
          <Header title='Support'>{newRequest}</Header>
          {!phone && (
            <h1
              className={
                subject
                  ? 'truncate text-sm font-medium'
                  : (heading ?? 'text-sm font-medium')
              }
            >
              {subject || 'Support'}
            </h1>
          )}
          <div className='ms-auto flex shrink-0 items-center gap-1'>
            {!phone && <div ref={setActions} />}
            {!phone && newRequest}
            {!isMobile && selected && !details && toggle}
          </div>
        </div>
        <Main fixed fluid className='p-0 md:p-0'>
          <div className='relative flex min-h-0 flex-1'>
            {isMobile && selected && !ticket && (
              <aside aria-label='Requests' className='w-full overflow-auto p-3'>
                <Requests account={selected.id} />
              </aside>
            )}
            <div
              className={`min-w-0 flex-1 overflow-auto ${!ticket ? (isMobile ? 'hidden' : 'grid place-items-center') : ''}`}
            >
              {account && ticket ? (
                <TicketBody
                  key={account + '/' + ticket}
                  ticket={{ account, id: ticket }}
                  staff={false}
                  actions={actions}
                  onClose={close}
                />
              ) : (
                <div className='flex flex-col items-center gap-3 p-6 text-center text-sm text-muted-foreground'>
                  <MessagesSquare className='mx-auto size-8' />
                  Select a request or choose New request.
                </div>
              )}
            </div>
          </div>
        </Main>
      </div>
      {!isMobile && details && selected && (
        <Details
          account={selected.id}
          id={ticket}
          thread={thread}
          toggle={toggle}
        />
      )}
    </div>
  )
}

function Details({
  toggle,
  account,
  id,
  thread,
}: {
  account: string
  id?: string
  toggle: React.ReactNode
  thread: ReturnType<typeof useTicket>
}) {
  const ticket = thread.isError ? undefined : thread.data?.ticket
  return (
    <aside
      aria-label='Request details'
      className='section-surface hidden w-60 shrink-0 flex-col border-s border-border/50 text-sm @min-[600px]/content:flex'
    >
      <header className='flex h-11 shrink-0 items-center justify-between border-b border-border/50 ps-4 pe-2'>
        <h2 className='font-medium'>Request details</h2>
        {toggle}
      </header>
      <div className='min-h-0 overflow-auto px-4 pb-4'>
        {ticket && ticket.account === account && ticket.id === id ? (
          <dl className='mt-5 space-y-4 wrap-anywhere'>
            {[
              ['Status', <StateBadge key='status' state={ticket.state} />],
              ['Opened by', ticket.openedName],
              ['Channel', requestChannelLabel(ticket)],
              ['Agent', ticket.box],
              ['Created', since(ticket.created)],
              ['Last update', since(ticket.updated)],
            ].map(
              ([label, value]) =>
                value && (
                  <div key={String(label)}>
                    <dt className='mb-1 text-xs text-muted-foreground'>
                      {label}
                    </dt>
                    <dd>{value}</dd>
                  </div>
                )
            )}
          </dl>
        ) : (
          <p className='mt-3 text-muted-foreground'>
            {!id
              ? 'Select a request to see its details.'
              : thread.isPending
                ? 'Loading details...'
                : 'Details unavailable.'}
          </p>
        )}
      </div>
    </aside>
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
