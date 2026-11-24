import { Link, useLocation } from '@tanstack/react-router'
import { cn } from '@/lib/utils'
import { CollapseButton } from './app-title'
import { sectionOf } from './data/sidebar-data'

// The second sidebar, as the Blacksmith console's GitHub Actions: a
// section with more than one page lists its pages beside the main sidebar,
// outside the raised main panel. Desktop only; on a phone the section's
// pages show as tabs at the top of the page (SectionTabs).
export function SectionSidebar() {
  const pathname = useLocation({ select: (l) => l.pathname })
  const section = sectionOf(pathname)
  if (!section) return null
  return (
    <nav
      aria-label={section.title}
      className='my-2 hidden w-52 shrink-0 flex-col gap-1 border-s border-sidebar-border px-2 py-1 md:flex'
    >
      <div className='flex h-11 items-center justify-between ps-2'>
        <h2 className='text-[17px] font-semibold text-strong'>
          {section.title}
        </h2>
        <CollapseButton />
      </div>
      {section.items.map((item) => {
        const active = pathname === item.url
        return (
          <Link
            key={item.url as string}
            to={item.url}
            className={cn(
              'flex h-8 items-center gap-2 rounded-md px-2 text-sm text-sidebar-foreground outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring [&>svg]:size-4 [&>svg]:shrink-0',
              active && 'bg-sidebar-accent font-medium text-strong'
            )}
          >
            {item.icon && <item.icon />}
            {item.title}
          </Link>
        )
      })}
    </nav>
  )
}

export function SectionTabs() {
  const pathname = useLocation({ select: (l) => l.pathname })
  const section = sectionOf(pathname)
  if (!section) return null
  return (
    <nav
      aria-label={section.title}
      className='mb-3 flex gap-1 overflow-x-auto md:hidden'
    >
      {section.items.map((item) => (
        <Link
          key={item.url as string}
          to={item.url}
          className={cn(
            'rounded-full border px-3 py-1 text-sm whitespace-nowrap',
            pathname === item.url
              ? 'border-strong/30 text-strong'
              : 'text-muted-foreground'
          )}
        >
          {item.title}
        </Link>
      ))}
    </nav>
  )
}
