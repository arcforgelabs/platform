import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check } from 'lucide-react'
import { toast } from 'sonner'
import { illustrations, useIllustration } from '@/lib/agent-palette'
import { type Claw, demo, sendJson } from '@/lib/api'
import { cn } from '@/lib/utils'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { MascotPreview } from '@/components/mascot-preview'
import { MASCOTS, mascotOf } from '@/components/mascots'

const names = Object.keys(MASCOTS)

// Save the agent's mascot for everyone on the box (worker/routes/
// appearance.ts). Demo mode changes the cached list only.
function useSetMascot(claw: Claw) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async (mascot: string) => {
      if (!demo)
        await sendJson(
          'PUT',
          `/api/claws/${encodeURIComponent(claw.name)}/mascot`,
          { mascot }
        )
      client.setQueryData<Claw[]>(['claws'], (all) =>
        all?.map((c) =>
          c.name === claw.name && c.appearance
            ? { ...c, appearance: { ...c.appearance, mascot } }
            : c
        )
      )
    },
    onSuccess: () => toast.success(`Avatar changed for ${claw.label}.`),
    onError: (e: Error) => toast.error(e.message),
  })
}

// Change avatar (Samuel, 25 Nov 2026: the word GitHub, Slack and Discord
// use; was Change mascot), from the agent card's menu (Samuel, 24 Nov 2026): the 20
// mascots in the card's pixel style. A click saves and closes.
export function MascotPicker({
  claw,
  open,
  onOpenChange,
  onCloseAutoFocus,
}: {
  claw: Claw
  open: boolean
  onOpenChange: (open: boolean) => void
  onCloseAutoFocus?: (e: Event) => void
}) {
  const illustration = useIllustration(claw)
  const current = mascotOf(claw)
  const setMascot = useSetMascot(claw)
  if (claw.appearance?.style !== 'pixel')
    return (
      <Dialog open={open} onOpenChange={onOpenChange}>
        <DialogContent
          className='flex max-h-[85svh] flex-col gap-4 sm:max-w-2xl'
          onCloseAutoFocus={onCloseAutoFocus}
        >
          <DialogHeader>
            <DialogTitle>Choose an avatar for {claw.label}</DialogTitle>
            <DialogDescription>Saved in this browser.</DialogDescription>
          </DialogHeader>
          <div className='grid min-h-0 grid-cols-3 gap-2 overflow-y-auto overscroll-contain p-1 sm:grid-cols-5'>
            {illustrations.map((id) => (
              <button
                type='button'
                key={id}
                aria-pressed={id === illustration.id}
                className='relative flex min-w-0 flex-col items-center gap-2 rounded-xl border bg-muted/40 px-1 py-3 text-xs hover:bg-primary/10 focus-visible:ring-2 focus-visible:ring-ring aria-pressed:border-primary aria-pressed:bg-primary/10'
                onClick={() => {
                  if (illustration.choose(id)) onOpenChange(false)
                  else toast.error('This browser could not save the avatar.')
                }}
              >
                <img
                  alt=''
                  className='size-14'
                  src={'/lobsterdex/' + id + '.svg'}
                />
                <span className='max-w-full truncate capitalize'>{id}</span>
                {illustration.id === id && (
                  <Check className='absolute end-1 top-1 size-4 text-primary' />
                )}
              </button>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    )
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className='sm:max-w-lg'
        onCloseAutoFocus={onCloseAutoFocus}
      >
        <DialogHeader>
          <DialogTitle>Change avatar — {claw.label}</DialogTitle>
          <DialogDescription>
            Everyone on this agent sees the new avatar.
          </DialogDescription>
        </DialogHeader>
        <div
          role='radiogroup'
          aria-label='Avatar'
          className='grid grid-cols-4 gap-2 sm:grid-cols-5'
        >
          {names.map((name) => {
            const on = name === current
            return (
              <button
                key={name}
                type='button'
                role='radio'
                aria-checked={on}
                aria-label={name[0].toUpperCase() + name.slice(1)}
                disabled={setMascot.isPending}
                onClick={() =>
                  setMascot.mutate(name, {
                    onSuccess: () => onOpenChange(false),
                  })
                }
                className={cn(
                  'relative flex aspect-square items-center justify-center rounded-lg bg-primary/10 text-primary transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50',
                  on ? 'ring-2 ring-primary' : 'hover:bg-primary/20'
                )}
              >
                <MascotPreview rows={MASCOTS[name]} />
                {on && (
                  <Check className='absolute end-1 top-1 size-3.5 text-primary' />
                )}
              </button>
            )
          })}
        </div>
      </DialogContent>
    </Dialog>
  )
}
