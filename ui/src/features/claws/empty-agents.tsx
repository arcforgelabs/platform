import { PixelIcon } from '@/components/pixel-icon'

// The Agents page with no agents: faded outlines of the cards to come, each
// with a faint pixel item, and a pixel robot asleep in the middle (Samuel,
// 24 Nov 2026: faded, playful, no engine noise). Decoration is hidden from
// screen readers; the words carry it.
const ghosts = ['rocket', 'cat', 'star', 'mug'] as const

export function EmptyAgents() {
  return (
    <div className='relative'>
      <div
        aria-hidden
        className='grid gap-4 [mask-image:linear-gradient(to_bottom,black_30%,transparent)] sm:grid-cols-2 xl:grid-cols-4'
      >
        {ghosts.map((item) => (
          <div
            key={item}
            className='rounded-xl border border-dashed border-foreground/15 max-sm:[&:nth-child(n+2)]:hidden sm:max-xl:[&:nth-child(n+3)]:hidden'
          >
            <div className='grid h-36 place-items-center border-b border-dashed border-foreground/15'>
              <PixelIcon
                name={item}
                item={item}
                bare
                className='size-12 text-foreground/15'
              />
            </div>
            <div className='space-y-2 p-4'>
              <div className='h-3 w-2/3 rounded-full bg-foreground/8' />
              <div className='h-2.5 w-1/3 rounded-full bg-foreground/5' />
            </div>
          </div>
        ))}
      </div>
      <div className='absolute inset-0 grid place-items-center px-6'>
        <div className='flex flex-col items-center gap-3 rounded-2xl bg-background/85 px-8 py-6 text-center shadow-[0_0_40px_24px_var(--background)] backdrop-blur-sm'>
          <div aria-hidden className='relative'>
            <PixelIcon
              name='robot'
              item='robot'
              bare
              className='size-14 text-primary'
            />
            <span className='absolute -top-2 -right-4 font-mono text-xs text-muted-foreground motion-safe:animate-pulse'>
              z<sup className='text-[0.6rem]'>z</sup>
            </span>
          </div>
          <div className='space-y-1'>
            <p className='font-medium text-strong'>No agents yet</p>
            <p className='text-sm text-muted-foreground'>
              Create one, or ask your Arc Forge contact to add you.
            </p>
          </div>
        </div>
      </div>
    </div>
  )
}
