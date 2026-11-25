import { useContext, useEffect } from 'react'
import { PixelIcon } from '@/components/pixel-icon'
import { SoonContext } from '@/components/soon-context'

// An hourglass: the one generic mark for a page that lands soon.
const HOURGLASS = [
  '.##########.',
  '..#......#..',
  '..#++++++#..',
  '...#++++#...',
  '....#++#....',
  '.....##.....',
  '.....##.....',
  '....#..#....',
  '...#....#...',
  '..#..++..#..',
  '..#++++++#..',
  '.##########.',
]

// The one generic "Coming soon" block, for a page that lands soon (Samuel,
// 25 Nov 2026): no agent art and nothing to press. It sits in the middle of
// the page, both ways, and the title stays at the top left (page.tsx). A
// bigger feature later gets its own preview instead, with a "tell me when
// it lands" form.
export function ComingSoon({ what }: { what: string }) {
  const { set: setSoon } = useContext(SoonContext)
  useEffect(() => {
    setSoon(true)
    return () => setSoon(false)
  }, [setSoon])
  return (
    <div className='flex min-h-[calc(100svh-12rem)] items-center justify-center'>
      <div className='flex w-full max-w-sm flex-col items-center gap-4 rounded-lg border bg-card px-6 py-8 text-center'>
        <PixelIcon
          name='coming-soon'
          rows={HOURGLASS}
          className='size-16 text-muted-foreground'
        />
        <span className='rounded-md border px-1.5 py-px text-[11px] font-medium text-muted-foreground'>
          Coming soon
        </span>
        <div>
          <p className='font-medium text-strong'>{what} is on the way.</p>
          <p className='text-sm text-muted-foreground'>
            It comes in a later release.
          </p>
        </div>
      </div>
    </div>
  )
}
