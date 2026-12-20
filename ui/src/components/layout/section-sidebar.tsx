import { useState } from 'react'
import { Link, useLocation } from '@tanstack/react-router'
import { LogOut, PanelLeft, SearchIcon } from 'lucide-react'
import { useMe } from '@/lib/api'
import { useSearch } from '@/context/search-provider'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'
import { sectionOf } from './data/sidebar-data'
import { SignOutDialog } from './sign-out-dialog'

function SignOut() {
  const [open, setOpen] = useState(false)
  const { data: me } = useMe()
  return (
    <>
      <button
        type='button'
        className='flex h-8 shrink-0 items-center gap-2 rounded-md px-2 text-sm text-sidebar-foreground hover:bg-sidebar-accent'
        onClick={() => setOpen(true)}
      >
        <LogOut className='size-4' />
        Log out
      </button>
      <SignOutDialog
        open={open}
        onOpenChange={setOpen}
        who={me?.email || me?.name || ''}
      />
    </>
  )
}

const KEY = 'section-panel'

function useSection() {
  const pathname = useLocation({ select: (l) => l.pathname })
  const staff = useMe().data?.staff
  const section = sectionOf(pathname)
  return section?.staffOnly && !staff ? undefined : section
}

function readOpen() {
  try {
    return localStorage.getItem(KEY) !== 'closed'
  } catch {
    return true
  }
}

// A small icon button with a tooltip, for the panel head.
function HeadButton({
  label,
  onClick,
  children,
}: {
  label: string
  onClick: () => void
  children: React.ReactNode
}) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button
          variant='ghost'
          size='icon'
          className='size-8 text-muted-foreground'
          onClick={onClick}
          aria-label={label}
        >
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side='bottom'>{label}</TooltipContent>
    </Tooltip>
  )
}

// The second sidebar, as the Blacksmith console's GitHub Actions: a
// section with more than one page lists its pages beside the main sidebar,
// outside the raised main panel. Desktop only; on a phone the section's
// pages show as tabs at the top of the page (SectionTabs).
export function SectionSidebar() {
  const section = useSection()
  const [open, setOpenState] = useState(readOpen)
  const { setOpen: openSearch } = useSearch()
  const setOpen = (v: boolean) => {
    setOpenState(v)
    try {
      localStorage.setItem(KEY, v ? 'open' : 'closed')
    } catch {
      /* The choice is a convenience only. */
    }
  }
  // Only a section has this panel, and only then the fold button shows
  // (Samuel, 24 Nov 2026, as the Blacksmith console).
  if (!section) return null
  if (!open)
    return (
      <div className='my-2 hidden shrink-0 border-s border-sidebar-border px-1 py-2 md:block'>
        <HeadButton
          label={`Show ${section.title}`}
          onClick={() => setOpen(true)}
        >
          <PanelLeft />
        </HeadButton>
      </div>
    )
  return (
    <nav
      aria-label={section.title}
      className='my-2 hidden w-52 shrink-0 flex-col gap-1 border-s border-sidebar-border px-2 py-1 md:flex'
    >
      <div className='flex h-11 items-center gap-0.5 ps-2'>
        <h2 className='me-auto text-[17px] font-semibold text-strong'>
          {section.title}
        </h2>
        <HeadButton label='Search' onClick={() => openSearch(true)}>
          <SearchIcon />
        </HeadButton>
        <HeadButton
          label={`Hide ${section.title}`}
          onClick={() => setOpen(false)}
        >
          <PanelLeft />
        </HeadButton>
      </div>
      {section.items.map((item) => (
        <Link
          key={item.url as string}
          to={item.url}
          activeOptions={{ exact: true, includeSearch: false }}
          className='flex h-8 items-center gap-2 rounded-md px-2 text-sm text-sidebar-foreground outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring aria-[current=page]:bg-sidebar-accent aria-[current=page]:font-medium aria-[current=page]:text-strong [&>svg]:size-4 [&>svg]:shrink-0'
        >
          {item.icon && <item.icon />}
          {item.title}
        </Link>
      ))}
      {section.title === 'Settings' && <SignOut />}
    </nav>
  )
}

export function SectionTabs() {
  const section = useSection()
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
          activeOptions={{ exact: true, includeSearch: false }}
          className='rounded-full border px-3 py-1 text-sm whitespace-nowrap text-muted-foreground aria-[current=page]:border-strong/30 aria-[current=page]:text-strong'
        >
          {item.title}
        </Link>
      ))}
      {section.title === 'Settings' && <SignOut />}
    </nav>
  )
}
