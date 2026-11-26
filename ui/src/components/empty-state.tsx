import { cn } from '@/lib/utils'
import { PixelIcon } from '@/components/pixel-icon'
import { type SPRITES } from '@/components/pixel-sprites'

// The one empty state of the console, from the Agents page (Samuel, 25 Nov
// 2026: it fills the space; a plain dashed box is the old pattern). Faded
// shapes of what will come here, cards or rows, then a pixel item and the
// words in the middle. The shapes are hidden from screen readers.
export function EmptyState({
  item,
  art,
  title,
  children,
  shape = 'rows',
  className,
}: {
  // A pixel item, or own 12 by 12 rows (art).
  item?: keyof typeof SPRITES
  art?: string[]
  title: string
  children?: React.ReactNode
  // What the page shows here when it has data.
  shape?: 'cards' | 'rows'
  className?: string
}) {
  return (
    <div className={cn('relative', className)}>
      {shape === 'cards' ? <GhostCards /> : <GhostRows />}
      <div className='absolute inset-0 grid place-items-center px-6'>
        <div className='flex flex-col items-center gap-3 rounded-lg bg-background/85 px-8 py-6 text-center shadow-[0_0_40px_24px_var(--background)] backdrop-blur-sm'>
          <PixelIcon
            name={item ?? title}
            item={item}
            rows={art}
            bare
            className='size-14 text-primary'
          />
          <div className='space-y-1'>
            <p className='font-medium text-strong'>{title}</p>
            {children && (
              <p className='text-sm text-muted-foreground'>{children}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

const ghosts = ['rocket', 'cat', 'star', 'mug'] as const

function GhostCards() {
  return (
    <div
      aria-hidden
      className='grid gap-4 [mask-image:linear-gradient(to_bottom,black_30%,transparent)] sm:grid-cols-2 xl:grid-cols-4'
    >
      {ghosts.map((item) => (
        <div
          key={item}
          className='rounded-lg bg-foreground/[0.03] max-sm:[&:nth-child(n+2)]:hidden sm:max-xl:[&:nth-child(n+3)]:hidden'
        >
          <div className='grid h-36 place-items-center'>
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
  )
}

const widths = ['w-2/5', 'w-1/3', 'w-1/2', 'w-1/4']

function GhostRows() {
  return (
    <div
      aria-hidden
      className='space-y-2 [mask-image:linear-gradient(to_bottom,black_30%,transparent)]'
    >
      {widths.map((w, i) => (
        <div
          key={i}
          className='flex h-12 items-center gap-4 rounded-lg bg-foreground/[0.03] px-4'
        >
          <div className={cn('h-3 rounded-full bg-foreground/8', w)} />
          <div className='ms-auto h-2.5 w-16 rounded-full bg-foreground/5' />
          <div className='h-2.5 w-10 rounded-full bg-foreground/5' />
        </div>
      ))}
    </div>
  )
}
