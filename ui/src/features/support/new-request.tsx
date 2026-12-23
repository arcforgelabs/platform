import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import {
  ArrowUp,
  Bot,
  CircleHelp,
  LoaderCircle,
  SquarePen,
  X,
} from 'lucide-react'
import { useClaws } from '@/lib/api'
import { consolePreview } from '@/lib/console-preview'
import { useCreateTicket, useTickets } from '@/lib/support-api'
import { Button } from '@/components/ui/button'
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
} from '@/components/ui/tooltip'
import { AgentAvatar } from '@/components/agent-avatar'
import { localTitle } from '../../../worker/account/local-title'

export function NewRequest({
  account,
  composing = false,
  onSelect,
}: {
  account?: string
  composing?: boolean
  onSelect?: () => void
}) {
  const navigate = useNavigate()
  const label = composing ? 'Cancel new request' : 'New request'
  const Icon = composing ? X : SquarePen
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          type='button'
          onClick={() => {
            onSelect?.()
            void navigate({
              to: '/support',
              search: { account, compose: composing ? undefined : true },
            })
          }}
          variant='ghost'
          size='icon'
          aria-label={label}
          className='size-8 rounded-full bg-foreground/5 text-muted-foreground hover:bg-foreground/10 hover:text-foreground'
        >
          <Icon aria-hidden className='size-[18px]' />
        </Button>
      </TooltipTrigger>
      <TooltipContent side='bottom'>{label}</TooltipContent>
    </Tooltip>
  )
}

export function RequestComposer({
  account,
  initialAgent,
  done,
}: {
  account?: string
  initialAgent?: string
  done: (id: string, account: string) => void
}) {
  const claws = useClaws()
  const agents =
    claws.data?.filter((c) => !c.account || c.account === account) ?? []
  const create = useCreateTicket()
  const tickets = useTickets(account)
  const [body, setBody] = useState('')
  const [box, setBox] = useState(initialAgent ?? 'none')
  const [topic, setTopic] = useState('General')
  const ready =
    body.trim() &&
    !create.isPending &&
    !tickets.isPending &&
    (box === 'none' || agents.some((c) => c.name === box))
  const trigger =
    'h-8 min-w-0 max-w-full gap-1.5 rounded-full border-0 bg-transparent px-2 text-xs text-muted-foreground shadow-none hover:bg-foreground/5 hover:text-foreground dark:bg-transparent'
  return (
    <section className='mx-auto flex min-h-full w-full max-w-[760px] flex-col justify-center px-4 pt-8 pb-[10vh] sm:px-6'>
      <h2 className='mb-6 text-center text-2xl font-semibold tracking-tight'>
        How can we help?
      </h2>
      <form
        className='rounded-3xl border border-foreground/10 bg-card p-3 shadow-sm transition-colors focus-within:border-foreground/20'
        onSubmit={(e) => {
          e.preventDefault()
          if (!ready) return
          const target = agents?.find((c) => c.name === box)
          const message =
            target && !target.account
              ? body.trim() +
                '\n\nAgent: ' +
                target.name +
                ' (' +
                new URL(target.url).host +
                ')'
              : body.trim()
          create.mutate(
            {
              body: message,
              account,
              box: target?.account ? box : null,
              ...(topic === 'General'
                ? consolePreview
                  ? { title: localTitle(body.trim()) }
                  : {}
                : { title: topic + ' \u00b7 ' + localTitle(body.trim()) }),
            },
            { onSuccess: ({ ticket }) => done(ticket.id, ticket.account) }
          )
        }}
      >
        <Textarea
          autoFocus
          aria-label='What went wrong?'
          placeholder='Message Arc Forge support...'
          maxLength={4000}
          rows={2}
          className='max-h-[35vh] min-h-16 resize-none border-0 bg-transparent px-2 py-1 shadow-none focus-visible:ring-0 dark:bg-transparent'
          disabled={create.isPending}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === 'Enter' &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault()
              e.currentTarget.form?.requestSubmit()
            }
          }}
        />
        <div className='mt-2 flex items-end gap-2'>
          <div className='flex min-w-0 flex-1 flex-wrap items-center gap-1'>
            <Select
              value={topic}
              onValueChange={setTopic}
              disabled={create.isPending}
            >
              <SelectTrigger aria-label='Topic' className={trigger}>
                <CircleHelp />
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {['General', 'Technical', 'Billing', 'Account access'].map(
                  (t) => (
                    <SelectItem key={t} value={t}>
                      {t}
                    </SelectItem>
                  )
                )}
              </SelectContent>
            </Select>
            <Select
              value={box}
              onValueChange={setBox}
              disabled={create.isPending}
            >
              <SelectTrigger aria-label='Agent' className={trigger}>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value='none'>
                  <Bot />
                  No agent
                </SelectItem>
                {agents.map((c) => (
                  <SelectItem key={c.name} value={c.name}>
                    <AgentAvatar claw={c} className='size-5' />
                    <span className='truncate'>{c.label}</span>
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Button
            type='submit'
            size='icon'
            className='size-9 shrink-0 rounded-full'
            aria-label='Send request'
            title='Send request'
            disabled={!ready}
          >
            {create.isPending ? (
              <LoaderCircle className='animate-spin' />
            ) : (
              <ArrowUp className='size-5' />
            )}
          </Button>
        </div>
      </form>
      {create.error && (
        <p role='alert' className='mt-2 text-center text-sm text-destructive'>
          {create.error.message}
        </p>
      )}
      <p className='mt-3 text-center text-xs text-muted-foreground'>
        Keep passwords and API keys out of your message.
      </p>
    </section>
  )
}
