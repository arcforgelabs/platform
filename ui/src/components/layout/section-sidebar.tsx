import { useState, useRef, useEffect } from 'react'
import { Link, useLocation } from '@tanstack/react-router'
import { LogOut, PanelLeft, SearchIcon } from 'lucide-react'
import { useMe } from '@/lib/api'
import { useSearch } from '@/context/search-provider'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'
import { sectionOf } from './data/sidebar-data'
import { useSectionPanel, SectionPanelContext } from './section-panel'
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

export function SectionPanelProvider({
  children,
}: {
  children: React.ReactNode
}) {
  const section = useSection()
  const [open, setOpenState] = useState(readOpen)
  const [peeked, setPeeked] = useState<string>()
  const preview = !!section && peeked === section.title
  const timer = useRef<number | undefined>(undefined)
  const trigger = useRef<HTMLElement | null>(null)
  const panel = useRef<HTMLElement | null>(null)
  const cancel = () => window.clearTimeout(timer.current)
  const close = () => {
    cancel()
    setPeeked(undefined)
  }
  const leave = () => {
    cancel()
    timer.current = window.setTimeout(() => {
      if (!panel.current?.contains(document.activeElement)) setPeeked(undefined)
    }, 220)
  }
  const peek = (element: HTMLElement, focus = false) => {
    if (open || !section) return
    trigger.current = element
    cancel()
    setPeeked(section.title)
    if (focus)
      requestAnimationFrame(() => panel.current?.querySelector('a')?.focus())
  }
  useEffect(() => {
    if (!preview) return
    function escape(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        setPeeked(undefined)
        trigger.current?.focus()
      }
    }
    function outside(e: Event) {
      if (
        e.target instanceof Node &&
        !panel.current?.contains(e.target) &&
        !trigger.current?.contains(e.target)
      )
        setPeeked(undefined)
    }
    document.addEventListener('keydown', escape)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('keydown', escape)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [preview])
  useEffect(() => () => window.clearTimeout(timer.current), [])
  const setOpen = (v: boolean) => {
    close()
    setOpenState(v)
    try {
      localStorage.setItem(KEY, v ? 'open' : 'closed')
    } catch {
      /* The choice is a convenience only. */
    }
  }
  return (
    <SectionPanelContext.Provider
      value={{
        section,
        open,
        setOpen,
        preview,
        peek,
        leave,
        cancel,
        close,
        panel,
      }}
    >
      {children}
    </SectionPanelContext.Provider>
  )
}

export function SectionSidebar() {
  const { setOpen: openSearch } = useSearch()
  const { section, open, setOpen, preview, leave, cancel, close, panel } =
    useSectionPanel()
  if (!section || (!open && !preview)) return null
  return (
    <div
      className={
        open
          ? 'hidden shrink-0 md:flex'
          : 'relative z-40 hidden w-0 shrink-0 md:flex'
      }
    >
      <nav
        aria-label={section.title}
        ref={panel}
        id='section-panel'
        onPointerEnter={cancel}
        onPointerLeave={leave}
        onFocus={cancel}
        onBlur={leave}
        className={
          'my-2 flex w-60 shrink-0 flex-col gap-1 overflow-y-auto border-s border-sidebar-border px-2 py-1 ' +
          (open
            ? ''
            : 'absolute inset-y-0 start-0 rounded-xl border bg-sidebar shadow-lg')
        }
      >
        <div className='flex h-11 items-center gap-0.5 ps-2'>
          <h2 className='me-auto text-base font-semibold whitespace-nowrap text-strong'>
            {section.title}
          </h2>
          <HeadButton label='Search' onClick={() => openSearch(true)}>
            <SearchIcon />
          </HeadButton>
          <HeadButton
            label={`${open ? 'Hide' : 'Pin'} ${section.title}`}
            onClick={() => setOpen(!open)}
          >
            <PanelLeft />
          </HeadButton>
        </div>
        {section.items.map((item) => (
          <Link
            key={item.url as string}
            to={item.url}
            onClick={close}
            search={section.title === 'People' ? true : undefined}
            activeOptions={{ exact: true, includeSearch: false }}
            className='flex h-8 items-center gap-2 rounded-md px-2 text-sm text-sidebar-foreground outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring aria-[current=page]:bg-sidebar-accent aria-[current=page]:font-medium aria-[current=page]:text-strong [&>svg]:size-4 [&>svg]:shrink-0'
          >
            {item.icon && <item.icon />}
            {item.title}
          </Link>
        ))}
        {section.title === 'Settings' && <SignOut />}
      </nav>
    </div>
  )
}

export function SectionTabs() {
  const section = useSection()
  if (!section) return null
  return (
    <nav
      aria-label={section.title}
      className={
        section.title === 'People'
          ? 'mb-4 grid grid-cols-2 border-b md:hidden'
          : 'mb-3 flex flex-wrap items-center gap-1 md:hidden'
      }
    >
      {section.items.map((item) => (
        <Link
          key={item.url as string}
          to={item.url}
          search={section.title === 'People' ? true : undefined}
          activeOptions={{ exact: true, includeSearch: false }}
          className={
            section.title === 'People'
              ? 'flex h-11 items-center justify-center gap-2 border-b-2 border-transparent text-sm font-medium text-muted-foreground focus-visible:ring-2 focus-visible:ring-inset aria-[current=page]:border-primary aria-[current=page]:text-strong'
              : 'rounded-full border px-3 py-1 text-sm whitespace-nowrap text-muted-foreground aria-[current=page]:border-strong/30 aria-[current=page]:text-strong'
          }
        >
          {section.title === 'People' && item.icon && (
            <item.icon aria-hidden className='size-4' />
          )}
          {item.title}
        </Link>
      ))}
      {section.title === 'Settings' && <SignOut />}
    </nav>
  )
}
