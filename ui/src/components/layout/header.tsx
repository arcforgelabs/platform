import { Menu } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { useSidebar } from '@/components/ui/sidebar'

type HeaderProps = React.HTMLAttributes<HTMLElement> & {
  /** The page title. Phones show it in the header, as upstream does. */
  title?: string
  /** Receives the phone action pill, for HeaderActions. */
  actionsRef?: (node: HTMLDivElement | null) => void
}

// Phone only: the OpenClaw Control UI floating header, a round menu button,
// the page title in the centre and a pill for the page action, over a fade
// instead of a bar and a line. Desktop has no top bar: the sidebar button
// sits in the sidebar head (AppTitle), as in the Blacksmith console.
export function Header({
  className,
  title,
  actionsRef,
  ...props
}: HeaderProps) {
  const { toggleSidebar } = useSidebar()
  return (
    <header
      className={cn(
        'pointer-events-none sticky top-0 z-40 h-16 md:hidden',
        className
      )}
      {...props}
    >
      <div className='grid h-full grid-cols-[minmax(45px,1fr)_minmax(0,auto)_minmax(45px,1fr)] items-center gap-1.5 bg-[linear-gradient(var(--bg-content)_53px,transparent)] px-3 pt-2'>
        <div className='flex items-center'>
          <Button
            variant='outline'
            size='icon'
            data-slot='sidebar-trigger'
            onClick={toggleSidebar}
            className='pointer-events-auto size-[45px] rounded-full border-0 bg-[var(--bg-hover)] shadow-[inset_0_0_0_1px_var(--border-strong)] [&_svg]:size-5'
          >
            <Menu />
            <span className='sr-only'>Open navigation</span>
          </Button>
        </div>
        {title && (
          <span
            aria-hidden
            className='min-w-0 truncate text-center text-[clamp(15px,4.6vw,16px)] font-semibold text-strong'
          >
            {title}
          </span>
        )}
        <div
          ref={actionsRef}
          data-header-actions
          className='pointer-events-auto col-start-3 flex h-[45px] items-center justify-self-end rounded-full bg-[var(--bg-hover)] px-[3px] shadow-[inset_0_0_0_1px_var(--border-strong)] empty:hidden'
        />
      </div>
    </header>
  )
}
