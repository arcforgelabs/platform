import { Menu, PanelLeft } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { Separator } from '@/components/ui/separator'
import { useSidebar } from '@/components/ui/sidebar'

type HeaderProps = React.HTMLAttributes<HTMLElement> & {
  /** The page title. Phones show it in the header, as upstream does. */
  title?: string
  /** Receives the phone action pill, for HeaderActions. */
  actionsRef?: (node: HTMLDivElement | null) => void
}

// Desktop: one sidebar button. Phone: the OpenClaw Control UI floating
// header, a round menu button, the page title in the centre and a pill for
// the page action, over a fade instead of a bar and a line.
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
        'z-40 h-16 max-md:pointer-events-none max-md:sticky max-md:top-0',
        className
      )}
      {...props}
    >
      <div className='grid h-full grid-cols-[minmax(45px,1fr)_minmax(0,auto)_minmax(45px,1fr)] items-center gap-1.5 bg-[linear-gradient(var(--bg-content)_53px,transparent)] px-3 pt-2 md:flex md:gap-4 md:bg-none md:p-4'>
        <div className='flex items-center gap-4'>
          <Button
            variant='outline'
            size='icon'
            data-slot='sidebar-trigger'
            onClick={toggleSidebar}
            className='pointer-events-auto max-md:size-[45px] max-md:rounded-full max-md:border-0 max-md:bg-[var(--bg-hover)] max-md:shadow-[inset_0_0_0_1px_var(--border-strong)] max-md:[&_svg]:size-5'
          >
            <Menu className='md:hidden' />
            <PanelLeft className='max-md:hidden' />
            <span className='sr-only'>Toggle Sidebar</span>
          </Button>
          <Separator orientation='vertical' className='h-6 max-md:hidden' />
        </div>
        {title && (
          <span
            aria-hidden
            className='min-w-0 truncate text-center text-[clamp(15px,4.6vw,16px)] font-semibold text-strong md:hidden'
          >
            {title}
          </span>
        )}
        <div
          ref={actionsRef}
          data-header-actions
          className='pointer-events-auto col-start-3 flex h-[45px] items-center justify-self-end rounded-full bg-[var(--bg-hover)] px-[3px] shadow-[inset_0_0_0_1px_var(--border-strong)] empty:hidden md:hidden'
        />
      </div>
    </header>
  )
}
