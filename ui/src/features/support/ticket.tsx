import { useLayoutEffect, useRef, useState } from 'react'
import {
  Bot,
  Mail,
  MessageSquare,
  MailOpen,
  LogOut,
  RotateCcw,
} from 'lucide-react'
import { createPortal } from 'react-dom'
import { ApiError } from '@/lib/api'
import { since } from '@/lib/format'
import {
  requestChannelLabel,
  type Ticket,
  type TicketState,
  useTicket,
  useTicketAction,
} from '@/lib/support-api'
import { cn } from '@/lib/utils'
import { useDrawerLayout, usePhoneHeader } from '@/hooks/use-mobile'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet'
import { Textarea } from '@/components/ui/textarea'
import { QueryView } from '@/components/page'
import { ReefRpc } from '@/components/reef-rpc'
import { useReadState } from './read-state'

// What each state means to the reader: a customer, or Arc Forge staff.
const customerLabel: Record<TicketState, string> = {
  open: 'Open',
  waiting: 'Open',
  closed: 'Resolved',
}
const staffLabel: Record<TicketState, string> = {
  open: 'Needs us',
  waiting: 'With customer',
  closed: 'Closed',
}

export function StateBadge({
  state,
  staff = false,
}: {
  state: TicketState

  staff?: boolean
}) {
  const yours = staff && state === 'open'
  return (
    <Badge
      className='shrink-0'
      variant={state === 'closed' ? 'outline' : yours ? 'default' : 'secondary'}
    >
      {(staff ? staffLabel : customerLabel)[state]}
    </Badge>
  )
}

const requestChannelIcons = {
  email: Mail,
  sms: MessageSquare,
  console: null,
  agent: Bot,
}

export function RequestChannel({
  channel,
  source,
}: Pick<Ticket, 'channel' | 'source'>) {
  const Icon = requestChannelIcons[channel ?? source]
  return (
    <>
      {' · '}
      <span className='inline-flex items-center gap-1 align-middle'>
        {Icon && <Icon aria-hidden='true' className='size-3 shrink-0' />}
        {requestChannelLabel({ channel, source })}
      </span>
    </>
  )
}

// One ticket in a side sheet: the messages, a reply box, close or open.
type TicketRef = Pick<Ticket, 'id' | 'account'>

export function TicketSheet({
  ticket,
  staff = false,
  onClose,
}: {
  ticket: TicketRef | null
  staff?: boolean
  onClose: () => void
}) {
  return (
    <Sheet open={!!ticket} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className='w-full overflow-y-auto sm:max-w-lg'>
        {ticket && (
          <TicketBody
            key={`${ticket.account}/${ticket.id}`}
            ticket={ticket}
            staff={staff}
          />
        )}
      </SheetContent>
    </Sheet>
  )
}

export function TicketBody({
  ticket: ref,
  actions,
  staff,
  onClose,
}: {
  ticket: TicketRef
  staff: boolean
  actions?: HTMLDivElement | null
  onClose?: () => void
}) {
  const thread = useTicket(ref, staff)
  const log = useRef<HTMLOListElement>(null)
  const messages = thread.data?.messages
  const latest = messages?.[messages.length - 1]?.id
  const inline = !!onClose
  const drawer = useDrawerLayout()
  const phone = usePhoneHeader()
  useLayoutEffect(() => {
    if (inline && log.current) log.current.scrollTop = log.current.scrollHeight
  }, [latest, inline])
  const decision = useTicketAction(
    thread.data?.ticket ?? ref,
    staff,
    thread.data?.replyKeys
  )
  const unavailable =
    thread.error instanceof ApiError && [403, 404].includes(thread.error.status)
  const ticket = unavailable ? undefined : thread.data?.ticket
  const {
    unread,
    markRead,
    markUnread,
    enabled,
    isPending,
    error: readError,
    retry,
  } = useReadState(
    staff || thread.isError ? undefined : ticket,
    messages?.[messages.length - 1],
    !staff
  )
  const readLabel = unread ? 'Mark as read' : 'Mark as unread'
  const closed = ticket?.state === 'closed'
  const endLabel = closed ? 'Reopen request' : 'End Conversation'
  const controls = ticket && !staff && (
    <div className='ms-auto flex items-center gap-3 text-muted-foreground'>
      {enabled && (
        <button
          type='button'
          className='rounded-md p-1.5 hover:bg-muted hover:text-foreground'
          disabled={isPending}
          aria-label={readLabel}
          title={readLabel}
          onClick={unread ? markRead : markUnread}
        >
          {unread ? <MailOpen size={18} /> : <Mail size={18} />}
        </button>
      )}
      <button
        type='button'
        className='rounded-md p-1.5 hover:bg-muted hover:text-foreground'
        aria-label={endLabel}
        title={endLabel}
        disabled={decision.isPending}
        onClick={() => decision.mutate({ state: closed ? 'open' : 'closed' })}
      >
        {closed ? <RotateCcw size={18} /> : <LogOut size={22} />}
      </button>
    </div>
  )
  const Header = onClose ? 'header' : SheetHeader
  const Title = onClose ? 'h2' : SheetTitle
  const Description = onClose ? 'p' : SheetDescription
  const Container = onClose ? 'section' : 'div'
  return (
    <Container
      role={onClose ? 'dialog' : undefined}
      aria-label={onClose ? (ticket?.title ?? 'Support request') : undefined}
      className={
        onClose
          ? 'mx-auto flex h-full max-w-3xl min-w-0 flex-col px-4 pb-5 md:px-6'
          : 'min-w-0 overflow-auto'
      }
    >
      <Header
        className={
          onClose
            ? cn(
                'relative flex flex-wrap items-center gap-1',
                drawer && 'pt-12'
              )
            : 'space-y-2 p-4'
        }
      >
        <Title
          className={cn(
            'font-semibold wrap-anywhere',
            onClose && (phone ? 'text-sm text-strong' : 'sr-only')
          )}
        >
          {ticket?.title ?? 'Support request'}
        </Title>
        {actions ? createPortal(controls, actions) : controls}
        {ticket && (staff || !inline) && (
          <Description className='text-sm text-muted-foreground'>
            {staff ? `Account ${ticket.account} · ` : ''}
            {ticket.box ? `Agent ${ticket.box} · ` : ''}
            Opened by {ticket.openedName}
            <RequestChannel
              channel={ticket.channel}
              source={ticket.source}
            /> · {since(ticket.created)}
          </Description>
        )}
        {onClose && drawer && (
          <Button
            className='absolute end-0 top-2'
            variant='ghost'
            size='sm'
            onClick={onClose}
          >
            Back to requests
          </Button>
        )}
      </Header>
      <div
        className={
          onClose
            ? 'flex min-h-0 flex-1 flex-col gap-3 overflow-auto pt-3 [&>[data-slot=badge]]:self-start'
            : 'space-y-4 px-4 pb-4'
        }
      >
        {readError && (
          <p role='alert' className='text-xs text-muted-foreground'>
            Could not sync read status.{' '}
            <button className='underline' onClick={retry}>
              Try again
            </button>
          </p>
        )}
        {unavailable ? (
          <p role='alert' className='text-sm text-muted-foreground'>
            This support request is unavailable.
          </p>
        ) : (
          <QueryView
            query={
              thread.isFetchNextPageError ? { ...thread, error: null } : thread
            }
            what='This ticket'
          >
            {({ ticket: live, messages }) => {
              const request = [...messages].reverse().find((m) => m.chatRequest)
              const reply = request && messages[messages.indexOf(request) + 1]
              return (
                <>
                  {(staff || closed) && (
                    <StateBadge state={live.state} staff={staff} />
                  )}
                  {thread.hasNextPage && (
                    <div>
                      <Button
                        type='button'
                        variant='outline'
                        size='sm'
                        disabled={thread.isFetchingNextPage}
                        onClick={() => void thread.fetchNextPage()}
                      >
                        {thread.isFetchingNextPage
                          ? 'Loading…'
                          : 'Show earlier messages'}
                      </Button>
                      {thread.isFetchNextPageError && (
                        <p
                          role='alert'
                          className='mt-2 text-sm text-destructive'
                        >
                          Earlier messages are temporarily unavailable.
                        </p>
                      )}
                    </div>
                  )}
                  <ol
                    ref={log}
                    aria-label='Conversation'
                    className={
                      onClose
                        ? 'min-h-28 flex-1 space-y-6 overflow-y-auto px-1 py-3'
                        : 'space-y-3'
                    }
                  >
                    {messages.map((m) => (
                      <li
                        key={m.id}
                        className={cn(
                          onClose
                            ? 'max-w-[82%] text-sm leading-relaxed wrap-anywhere'
                            : 'rounded-lg border p-3 text-sm',
                          onClose &&
                            m.kind === 'customer' &&
                            'ms-auto [&>div]:justify-end [&>p]:rounded-2xl [&>p]:rounded-ee-md [&>p]:bg-card [&>p]:px-4 [&>p]:py-3',
                          !onClose && m.kind === 'staff' && 'bg-muted'
                        )}
                      >
                        <div className='mb-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground'>
                          {m.kind === 'agent' &&
                            (m.sessionLink ? (
                              <Badge asChild variant='outline'>
                                <a
                                  href={m.sessionLink}
                                  target='_blank'
                                  rel='noreferrer'
                                  aria-label='Open the original OpenClaw session in a new tab'
                                >
                                  <Bot aria-hidden='true' />
                                  Sent by OpenClaw
                                </a>
                              </Badge>
                            ) : (
                              <Badge variant='outline'>
                                <Bot aria-hidden='true' />
                                Sent by OpenClaw
                              </Badge>
                            ))}
                          <span>
                            {m.kind === 'staff'
                              ? `Arc Forge support · ${m.author}`
                              : m.author}
                            {m.originBox && ` · Box ${m.originBox}`} ·{' '}
                            {since(m.at)}
                          </span>
                        </div>
                        <p className='whitespace-pre-wrap'>{m.body}</p>
                      </li>
                    ))}
                  </ol>
                  {!staff &&
                    live.account === 'cw42km' &&
                    live.box === 'cw42km' &&
                    live.source === 'console' &&
                    request && (
                      <>
                        <ReefRpc
                          key={request.id}
                          invite={{
                            id: request.id,
                            superseded:
                              live.state === 'closed' ||
                              messages[messages.length - 1]?.id !== request.id,
                            at: request.at,
                            declinedAt:
                              reply?.kind === 'customer' &&
                              reply.body === 'I decline this channel check.'
                                ? reply.at
                                : undefined,
                            busy: decision.isPending,
                            decline: () =>
                              decision.mutate({
                                body: 'I decline this channel check.',
                              }),
                          }}
                        />
                      </>
                    )}
                  <ReplyForm ticket={live} staff={staff} act={decision} />
                </>
              )
            }}
          </QueryView>
        )}
      </div>
    </Container>
  )
}

function ReplyForm({
  ticket,
  staff,
  act,
}: {
  ticket: Ticket
  staff: boolean
  act: ReturnType<typeof useTicketAction>
}) {
  const [body, setBody] = useState('')

  const run = (input: Parameters<typeof act.mutate>[0], clear = false) => {
    act.mutate(input, {
      onSuccess: () => {
        if (clear) setBody((current) => (current === body ? '' : current))
      },
    })
  }
  const closed = ticket.state === 'closed'
  return (
    <form
      className={
        staff
          ? 'space-y-3'
          : 'space-y-2 rounded-2xl border bg-card p-3 focus-within:border-ring'
      }
      onSubmit={(e) => {
        e.preventDefault()
        if (body.trim()) run({ body: body.trim() }, true)
      }}
    >
      <Label className={staff ? '' : 'sr-only'} htmlFor='ticket-reply'>
        Reply
      </Label>
      <Textarea
        id='ticket-reply'
        rows={staff ? 4 : 2}
        placeholder={staff ? undefined : 'Reply to Arc Forge…'}
        className={
          staff
            ? undefined
            : 'min-h-14 resize-none border-none bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent'
        }
        maxLength={4000}
        value={body}
        onChange={(e) => setBody(e.target.value)}
      />

      {act.error && (
        <p role='alert' className='text-sm text-destructive'>
          {act.error.message}
        </p>
      )}
      <div className='flex flex-wrap items-center gap-2'>
        <Button
          className={staff ? undefined : 'order-last ms-auto rounded-full'}
          type='submit'
          disabled={!body.trim() || act.isPending}
        >
          {staff ? 'Send to customer' : closed ? 'Send and reopen' : 'Send'}
        </Button>
        {staff && (
          <Button
            type='button'
            variant='outline'
            disabled={!body.trim() || act.isPending}
            onClick={() => run({ body: body.trim(), state: 'closed' }, true)}
          >
            Send and close
          </Button>
        )}
        {staff && (
          <Button
            type='button'
            variant='ghost'
            disabled={act.isPending}
            onClick={() => run({ state: closed ? 'open' : 'closed' })}
          >
            {closed ? 'Open again' : 'Close ticket'}
          </Button>
        )}
      </div>
    </form>
  )
}
