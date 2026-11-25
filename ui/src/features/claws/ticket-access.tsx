import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { demo, getJson, sendJson } from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'

type Level = 'none' | 'read' | 'write'
type Access = {
  own: Level
  for: Level
  boxes: Record<string, { opened: Level; for: Level }>
  anyBox: Level
  account: Level
}
type Wire = { access: Access; boxes: { id: string; label: string }[] }

const levelName: Record<Level, string> = {
  none: 'No access',
  read: 'Read',
  write: 'Read and write',
}

function LevelPick({
  label,
  value,
  onChange,
}: {
  label: string
  value: Level
  onChange: (l: Level) => void
}) {
  return (
    <label className='flex items-center justify-between gap-3 text-sm'>
      <span>{label}</span>
      <select
        aria-label={label}
        className='rounded-md border bg-background p-1.5'
        value={value}
        onChange={(e) => onChange(e.target.value as Level)}
      >
        {(Object.keys(levelName) as Level[]).map((l) => (
          <option key={l} value={l}>
            {levelName[l]}
          </option>
        ))}
      </select>
    </label>
  )
}

// What this agent may do with support tickets from its chat, through the
// Arc Forge plugin (worker/ticket-access.ts). The console holds this limit;
// the plugin on the box can only narrow it.
export function TicketAccess({
  box,
  label,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  box: string
  label: string
  open: boolean
  onOpenChange: (open: boolean) => void
  onCloseAutoFocus: (event: Event) => void
}) {
  const path = '/api/claws/' + encodeURIComponent(box) + '/ticket-access'
  const query = useQuery({
    queryKey: ['ticket-access', path],
    enabled: open && !demo,
    queryFn: () => getJson<Wire>(path),
  })
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className='max-h-[90dvh] overflow-y-auto'
        onCloseAutoFocus={onCloseAutoFocus}
      >
        <DialogHeader>
          <DialogTitle className='pe-6'>Ticket access — {label}</DialogTitle>
          <DialogDescription>
            What this agent may do with support tickets from its chat. Write
            lets it reply, close and open again. Settings on the box can only
            give it less.
          </DialogDescription>
        </DialogHeader>
        {demo ? (
          <p className='text-sm'>Ticket access needs a connected box.</p>
        ) : !query.data ? (
          <p>Loading…</p>
        ) : (
          <AccessForm
            path={path}
            wire={query.data}
            saved={() => query.refetch()}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function AccessForm({
  path,
  wire,
  saved,
}: {
  path: string
  wire: Wire
  saved: () => void
}) {
  const [access, setAccess] = useState<Access>(wire.access)
  const save = useMutation({
    mutationFn: (a: Access) => sendJson<Wire>('PUT', path, a),
    onSuccess: saved,
  })
  const set = (k: 'own' | 'for' | 'anyBox' | 'account') => (l: Level) =>
    setAccess({ ...access, [k]: l })
  const setBox = (id: string, k: 'opened' | 'for') => (l: Level) => {
    const cur = access.boxes[id] ?? { opened: 'none', for: 'none' }
    setAccess({
      ...access,
      boxes: { ...access.boxes, [id]: { ...cur, [k]: l } },
    })
  }
  return (
    <form
      className='space-y-4'
      onSubmit={(e) => {
        e.preventDefault()
        save.mutate(access)
      }}
    >
      <div className='space-y-2'>
        <LevelPick
          label='Tickets this agent opened'
          value={access.own}
          onChange={set('own')}
        />
        <LevelPick
          label='Tickets for this agent'
          value={access.for}
          onChange={set('for')}
        />
      </div>
      {wire.boxes.length > 0 && (
        <fieldset className='space-y-2'>
          <legend className='mb-1 text-sm font-medium'>Other agents</legend>
          {wire.boxes.map((b) => (
            <div key={b.id} className='space-y-1 rounded-lg border p-2'>
              <LevelPick
                label={`Tickets ${b.label} opened`}
                value={access.boxes[b.id]?.opened ?? 'none'}
                onChange={setBox(b.id, 'opened')}
              />
              <LevelPick
                label={`Tickets for ${b.label}`}
                value={access.boxes[b.id]?.for ?? 'none'}
                onChange={setBox(b.id, 'for')}
              />
            </div>
          ))}
        </fieldset>
      )}
      <div className='space-y-2'>
        <LevelPick
          label='Tickets for any agent'
          value={access.anyBox}
          onChange={set('anyBox')}
        />
        <LevelPick
          label='Every ticket in the account'
          value={access.account}
          onChange={set('account')}
        />
      </div>
      {save.error && (
        <p role='alert' className='text-sm text-destructive'>
          {save.error.message}
        </p>
      )}
      {save.isSuccess && (
        <p className='text-sm text-muted-foreground'>Saved.</p>
      )}
      <Button type='submit' disabled={save.isPending}>
        Save
      </Button>
    </form>
  )
}
