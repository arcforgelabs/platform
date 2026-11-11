import { Fragment, useState } from 'react'
import { toast } from 'sonner'
import {
  type SupportRequest,
  type SupportState,
  useSupport,
} from '@/lib/console-api'
import { since } from '@/lib/format'
import { matches } from '@/lib/search'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { More } from '@/components/more'
import { Page, QueryView } from '@/components/page'
import { NewRequest } from './new-request'

const stateLabel: Record<SupportState, string> = {
  new: 'New',
  fixing: 'Fixing',
  waiting: 'Your reply',
  live: 'Live · rate it',
  closed: 'Closed',
}

export function Support() {
  const query = useSupport()
  const [search, setSearch] = useState('')
  return (
    <Page title='Support'>
      <CollectionToolbar
        search={search}
        onSearch={setSearch}
        label='Search requests'
      >
        <NewRequest />
      </CollectionToolbar>
      <QueryView query={query} what='The support list'>
        {(requests) => <SupportView requests={requests} search={search} />}
      </QueryView>
    </Page>
  )
}

// Open requests first, one row each. A tap on the title shows the progress.
// Closed requests stay behind "Closed".
function SupportView({
  requests,
  search,
}: {
  requests: SupportRequest[]
  search: string
}) {
  const found = requests.filter((r) => matches(search, r.title, r.app))
  const open = found.filter((r) => r.state !== 'closed')
  const closed = found.filter((r) => r.state === 'closed')

  if (search.trim() && found.length === 0) return <NoMatch search={search} />
  return (
    <div className='space-y-6'>
      {open.length === 0 ? (
        <div className='rounded-xl border border-dashed p-8 text-center text-muted-foreground'>
          No open requests.
        </div>
      ) : (
        <RequestTable requests={open} />
      )}
      {closed.length > 0 && (
        <More label={`Closed (${closed.length})`}>
          <RequestTable requests={closed} />
        </More>
      )}
    </div>
  )
}

function RequestTable({ requests }: { requests: SupportRequest[] }) {
  const [openRow, setOpenRow] = useState<string | null>(null)
  return (
    <div className='rounded-xl border bg-card'>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className='ps-4'>Request</TableHead>
            <TableHead className='max-sm:hidden'>For</TableHead>
            <TableHead className='max-sm:hidden'>Updated</TableHead>
            <TableHead className='pe-4 text-end'>Status</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {requests.map((r) => {
            const open = openRow === r.id
            return (
              <Fragment key={r.id}>
                <TableRow className={cn(open && 'border-b-0')}>
                  <TableCell className='ps-4'>
                    <button
                      type='button'
                      aria-expanded={open}
                      onClick={() => setOpenRow(open ? null : r.id)}
                      className='min-h-11 cursor-pointer rounded-sm text-start font-medium whitespace-normal outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'
                    >
                      <span className='block'>{r.title}</span>
                      <span className='block text-xs font-normal text-muted-foreground sm:hidden'>
                        {r.app} · {since(r.updated)}
                      </span>
                    </button>
                  </TableCell>
                  <TableCell className='text-muted-foreground max-sm:hidden'>
                    {r.app}
                  </TableCell>
                  <TableCell className='text-muted-foreground max-sm:hidden'>
                    {since(r.updated)}
                  </TableCell>
                  <TableCell className='pe-4 text-end'>
                    <StateBadge request={r} />
                  </TableCell>
                </TableRow>
                {open && (
                  <TableRow className='hover:bg-transparent'>
                    <TableCell
                      colSpan={4}
                      className='px-4 pb-4 whitespace-normal'
                    >
                      <Progress request={r} />
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}

function Progress({ request }: { request: SupportRequest }) {
  const current = request.steps.findIndex((s) => !s.at)
  return (
    <div className='max-w-xl'>
      {request.demoDetails && (
        <p className='mb-4 text-sm text-muted-foreground'>
          Demo only · {request.demoDetails.claw} · Requested priority:{' '}
          {request.demoDetails.priority}. Not sent.
        </p>
      )}
      <ol className='space-y-3 border-s ps-4'>
        {request.steps.map((s, i) => (
          <li key={s.label} className='relative'>
            <span
              aria-hidden
              className={cn(
                'absolute -start-[21px] top-1.5 size-2.5 rounded-full border bg-background',
                s.at && 'border-foreground bg-foreground',
                i === current && 'border-foreground ring-2 ring-foreground/30'
              )}
            />
            <div
              className={cn(
                'text-sm font-medium',
                !s.at && i !== current && 'text-muted-foreground'
              )}
            >
              {s.label}
            </div>
            {s.note && (
              <div className='text-xs text-muted-foreground'>{s.note}</div>
            )}
          </li>
        ))}
      </ol>
      <Button
        variant='outline'
        size='sm'
        className='mt-4'
        onClick={() => toast('Notes come with the support connection.')}
      >
        Add a note
      </Button>
    </div>
  )
}

function StateBadge({ request }: { request: SupportRequest }) {
  const label =
    request.state === 'closed' && request.rating
      ? `Closed · ${request.rating}`
      : stateLabel[request.state]
  return (
    <Badge
      className='shrink-0'
      variant={
        request.state === 'closed'
          ? 'outline'
          : request.state === 'waiting'
            ? 'default'
            : 'secondary'
      }
    >
      {label}
    </Badge>
  )
}
