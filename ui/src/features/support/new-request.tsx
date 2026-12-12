import { useState } from 'react'
import { Plus } from 'lucide-react'
import { type Claw, useClaws } from '@/lib/api'
import { useCreateTicket } from '@/lib/support-api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
  SheetTrigger,
} from '@/components/ui/sheet'
import { Textarea } from '@/components/ui/textarea'

export function NewRequest({ account }: { account?: string }) {
  const [open, setOpen] = useState(false)
  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button>
          <Plus /> New request
        </Button>
      </SheetTrigger>
      <RequestSheet open={open} account={account} done={() => setOpen(false)} />
    </Sheet>
  )
}

// Contact support, from an agent card's menu (Samuel, 25 Nov 2026): the same
// form, about this one agent. The ticket stores the agent's box ID and the
// account, so staff see which box needs help. Access for staff is not set
// here.
export function ContactSupport({
  agent,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  agent: Claw
  open: boolean
  onOpenChange: (open: boolean) => void
  onCloseAutoFocus?: (e: Event) => void
}) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <RequestSheet
        open={open}
        agent={agent}
        done={() => onOpenChange(false)}
        onCloseAutoFocus={onCloseAutoFocus}
      />
    </Sheet>
  )
}

function RequestSheet({
  open,
  agent,
  account,
  done,
  onCloseAutoFocus,
}: {
  open: boolean
  agent?: Claw
  account?: string
  done: () => void
  onCloseAutoFocus?: (e: Event) => void
}) {
  return (
    <SheetContent
      className='w-full overflow-y-auto sm:max-w-md'
      onCloseAutoFocus={onCloseAutoFocus}
    >
      <SheetHeader>
        <SheetTitle>
          {agent ? 'Contact support' : 'New support request'}
        </SheetTitle>
        <SheetDescription>
          Arc Forge support reads it and answers on the Support page. Do not
          enter passwords or keys.
        </SheetDescription>
      </SheetHeader>
      <div className='px-4 pb-4'>
        {open && <RequestForm agent={agent} account={account} done={done} />}
      </div>
    </SheetContent>
  )
}

function RequestForm({
  agent,
  account,
  done,
}: {
  agent?: Claw
  account?: string
  done: () => void
}) {
  const claws = useClaws()
  const create = useCreateTicket()
  const [title, setTitle] = useState(agent ? `Help with ${agent.label}` : '')
  const [body, setBody] = useState('')
  const [box, setBox] = useState(agent?.name ?? '')
  const ready = title.trim() && body.trim()
  return (
    <form
      className='space-y-5'
      onSubmit={(e) => {
        e.preventDefault()
        // A box with an account goes to that account, with the box set. A
        // legacy box has no account: the ticket names it in the text.
        const legacy = agent && !agent.account
        create.mutate(
          {
            title: title.trim(),
            body: legacy
              ? `${body.trim()}\n\nAgent: ${agent.name} (${new URL(agent.url).host})`
              : body.trim(),
            box: legacy ? null : box || null,
            account: agent?.account ?? account,
          },
          { onSuccess: done }
        )
      }}
    >
      <div className='space-y-2'>
        <Label htmlFor='support-title'>Short title</Label>
        <Input
          id='support-title'
          maxLength={120}
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>
      <div className='space-y-2'>
        <Label htmlFor='support-details'>What went wrong?</Label>
        <Textarea
          id='support-details'
          maxLength={4000}
          rows={6}
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />
      </div>
      {agent ? (
        <div className='space-y-1 rounded-md border bg-muted/40 p-3'>
          <p className='text-xs text-muted-foreground'>About this agent</p>
          <p className='font-medium text-strong'>{agent.label}</p>
          <p className='font-mono text-xs text-muted-foreground'>
            {new URL(agent.url).host}
          </p>
        </div>
      ) : (
        <div className='space-y-2'>
          <Label htmlFor='support-claw'>Agent</Label>
          <select
            id='support-claw'
            className='block w-full rounded-md border bg-background p-2'
            value={box}
            onChange={(e) => setBox(e.target.value)}
          >
            <option value=''>Not about one agent</option>
            {(claws.data ?? [])
              .filter((c) => !account || c.account === account)
              .map((c) => (
                <option key={c.name} value={c.name}>
                  {c.label}
                </option>
              ))}
          </select>
        </div>
      )}
      {create.error && (
        <p role='alert' className='text-sm text-destructive'>
          {create.error.message}
        </p>
      )}
      <Button
        type='submit'
        className='w-full'
        disabled={!ready || create.isPending}
      >
        {create.isPending ? 'Please wait' : 'Send request'}
      </Button>
    </form>
  )
}
