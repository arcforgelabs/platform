import { useContext, useEffect, useRef, useState } from 'react'
import { MASCOTS } from '@/components/mascots'
import { PixelRain, type Pointer } from '@/components/pixel-rain'
import { SoonContext } from '@/components/soon-context'

const names = Object.keys(MASCOTS)

// The same mascot for the same page every time.
function mascotFor(what: string) {
  let h = 0
  for (const c of what) h = (h * 31 + c.charCodeAt(0)) >>> 0
  return names[h % names.length]
}

// "Coming soon" in the card's pixel style: a mascot on the 10% accent tint,
// with the rain on hover, then one line of text (Samuel, 24 Nov 2026: not a
// bland empty box).
export function ComingSoon({ what }: { what: string }) {
  const { set: setSoon } = useContext(SoonContext)
  useEffect(() => {
    setSoon(true)
    return () => setSoon(false)
  }, [setSoon])
  const [hover, setHover] = useState(false)
  const pointer = useRef<Pointer>({ x: 0.5, y: 0.5, at: 0, inside: false })
  return (
    <div
      className='mx-auto mt-8 max-w-xl overflow-hidden rounded-xl border bg-card'
      onPointerEnter={() => {
        pointer.current.inside = true
        setHover(true)
      }}
      onPointerLeave={() => {
        pointer.current.inside = false
        setHover(false)
      }}
      onPointerMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect()
        pointer.current.x = (e.clientX - r.left) / r.width
        pointer.current.y = (e.clientY - r.top) / r.height
        pointer.current.at = performance.now()
      }}
    >
      <div className='relative h-56 bg-primary/10 text-primary'>
        <PixelRain
          mascot={mascotFor(what)}
          active={hover}
          pointer={pointer}
          className='absolute inset-0'
        />
        <span className='absolute end-3 top-3 rounded-md border border-primary/40 bg-background/60 px-1.5 py-px text-[11px] font-medium text-primary'>
          Coming soon
        </span>
      </div>
      <div className='px-6 py-5 text-center'>
        <p className='font-medium text-strong'>{what} is not connected yet.</p>
        <p className='text-sm text-muted-foreground'>
          It comes in a later release.
        </p>
      </div>
    </div>
  )
}
