import { useRef, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Pencil } from 'lucide-react'
import { toast } from 'sonner'
import { type Claw, demo, sendJson } from '@/lib/api'
import { cn } from '@/lib/utils'

// A gateway report confirms the active name. A blank name requests the
// original inventory name.
function useRename(claw: Claw) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (label: string) => {
      const saved = demo
        ? {
            label: label.trim() || claw.name,
            pending: false,
            platformOnly: true,
          }
        : await sendJson<{
            label: string
            pending: boolean
            platformOnly?: boolean
          }>('PUT', `/api/claws/${encodeURIComponent(claw.name)}/label`, {
            label: label.trim() || null,
          })
      client.setQueryData<Claw[]>(['claws'], (all) =>
        all?.map((c) =>
          c.name !== claw.name
            ? c
            : saved.pending
              ? { ...c, nameUpdate: { target: saved.label, state: 'pending' } }
              : { ...c, label: saved.label, nameUpdate: undefined }
        )
      )
      if (!demo) await client.invalidateQueries({ queryKey: ['claws'] })
      return saved
    },
    onSuccess: (saved) =>
      toast.success(
        saved.pending
          ? 'Name change queued for OpenClaw.'
          : saved.platformOnly
            ? `Platform name saved as ${saved.label}.`
            : `Name saved as ${saved.label}.`
      ),
    onError: (e: Error) => toast.error(e.message),
  })
}

// The agent's name on its card. An Owner or Admin sees a pencil on hover
// and renames the agent in place (Samuel, 25 Nov 2026): Enter or leaving
// the field saves, Escape cancels. The name shows exactly as written.
export function AgentName({
  claw,
  canRename,
  className,
}: {
  claw: Claw
  canRename: boolean
  className?: string
}) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(claw.label)
  const rename = useRename(claw)
  // Enter, Escape and blur can all end one edit; only the first counts, so
  // Escape never saves and Enter never saves twice.
  const done = useRef(false)
  const save = () => {
    if (done.current) return
    done.current = true
    setEditing(false)
    if (draft.trim() !== claw.label || claw.nameUpdate) rename.mutate(draft)
  }

  if (editing)
    return (
      <input
        autoFocus
        aria-label={`Name of ${claw.label}`}
        value={draft}
        maxLength={60}
        onChange={(e) => setDraft(e.target.value)}
        onBlur={save}
        onKeyDown={(e) => {
          if (e.key === 'Enter') save()
          if (e.key === 'Escape') {
            done.current = true
            setDraft(claw.label)
            setEditing(false)
          }
        }}
        className={cn(
          'relative z-[2] min-w-0 flex-1 rounded-md border border-input bg-background px-1.5 py-0.5 leading-tight font-normal text-strong outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50',
          className
        )}
      />
    )

  return (
    <span className='group/name flex min-w-0 items-center gap-1.5'>
      <h3
        className={cn(
          'min-w-0 truncate leading-tight font-normal text-strong',
          className
        )}
      >
        {claw.label}
      </h3>
      {canRename && (
        <button
          type='button'
          disabled={rename.isPending}
          aria-label={`Rename ${claw.label}`}
          onClick={() => {
            done.current = false
            setDraft(claw.nameUpdate?.target ?? claw.label)
            setEditing(true)
          }}
          className='relative z-[2] flex size-6 shrink-0 items-center justify-center rounded-md text-muted-foreground opacity-0 transition-opacity outline-none group-hover/name:opacity-100 hover:bg-accent hover:text-strong focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-ring/50 [@media(hover:none)]:opacity-100'
        >
          <Pencil className='size-3.5' />
        </button>
      )}
    </span>
  )
}
