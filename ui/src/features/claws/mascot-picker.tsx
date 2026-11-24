import { useEffect, useRef } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check } from 'lucide-react'
import { toast } from 'sonner'
import { type Claw, demo, sendJson } from '@/lib/api'
import { cn } from '@/lib/utils'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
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
    onSuccess: () => toast.success(`Mascot changed for ${claw.label}.`),
    onError: (e: Error) => toast.error(e.message),
  })
}

// One mascot drawn as the card draws it (pixel-rain.tsx): each sprite pixel
// a filled square with a one-pixel gap, '#' full and '+' at 45%, on whole
// device pixels so no cell blurs or drops out at any screen scale (Samuel,
// 24 Nov 2026: the first previews, a scaled SVG, were not true to the art).
const CELL = 5 // CSS px per sprite pixel; the card uses 7

function MascotPreview({ rows }: { rows: string[] }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const cv = ref.current
    const ctx = cv?.getContext('2d')
    if (!cv || !ctx) return
    const dpr = window.devicePixelRatio || 1
    const cell = Math.max(2, Math.round(CELL * dpr))
    const gap = Math.max(1, Math.round(dpr))
    cv.width = cv.height = 12 * cell
    cv.style.width = cv.style.height = `${(12 * cell) / dpr}px`
    ctx.clearRect(0, 0, cv.width, cv.height)
    ctx.fillStyle = getComputedStyle(cv).color
    rows.forEach((row, y) =>
      [...row].forEach((c, x) => {
        if (c !== '#' && c !== '+') return
        ctx.globalAlpha = c === '#' ? 1 : 0.45
        ctx.fillRect(x * cell, y * cell, cell - gap, cell - gap)
      })
    )
  }, [rows])
  return (
    <canvas
      ref={ref}
      aria-hidden
      className='block text-primary [image-rendering:pixelated]'
    />
  )
}

// Change mascot, from the agent card's menu (Samuel, 24 Nov 2026): the 20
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
  const current = mascotOf(claw)
  const setMascot = useSetMascot(claw)
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className='sm:max-w-lg'
        onCloseAutoFocus={onCloseAutoFocus}
      >
        <DialogHeader>
          <DialogTitle>Change mascot — {claw.label}</DialogTitle>
          <DialogDescription>
            Everyone on this agent sees the new mascot.
          </DialogDescription>
        </DialogHeader>
        <div
          role='radiogroup'
          aria-label='Mascot'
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
