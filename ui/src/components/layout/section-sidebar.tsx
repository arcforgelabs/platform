import { useState, useRef, useEffect } from 'react'
import { Link, useLocation, useNavigate } from '@tanstack/react-router'
import {
  LogOut,
  PanelLeft,
  Plug,
  Sparkles,
  WandSparkles,
  LayoutTemplate,
} from 'lucide-react'
import { useMe } from '@/lib/api'
import { usePhoneHeader } from '@/hooks/use-mobile'
import { useSidebar } from '@/components/ui/sidebar'
import { Requests } from '@/features/support'
import { Button } from '../ui/button'
import { Tooltip, TooltipContent, TooltipTrigger } from '../ui/tooltip'
import { sidebarData, sectionOf } from './data/sidebar-data'
import { PilotInbox } from './pilot-inbox'
import { useSectionPanel, SectionPanelContext } from './section-panel'
import { SignOutDialog } from './sign-out-dialog'
import { useOrganisation } from './use-organisation'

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
          data-panel-focus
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
  const current = useSection()
  const navigate = useNavigate()
  const { isMobile } = useSidebar()
  const [open, setOpenState] = useState(readOpen)
  const [peeked, setPeeked] = useState<typeof current>()
  if (isMobile && peeked) setPeeked(undefined)
  const preview = !isMobile && !!peeked
  const section = preview ? peeked : current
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
      if (
        !panel.current?.contains(document.activeElement) ||
        !document.activeElement?.matches(':focus-visible')
      )
        setPeeked(undefined)
    }, 130)
  }
  const peek = (
    element: HTMLElement,
    target: NonNullable<typeof current>,
    focus = false
  ) => {
    if (open) return
    trigger.current = element
    cancel()
    if (!focus && !preview) {
      timer.current = window.setTimeout(() => setPeeked(target), 300)
      return
    }
    setPeeked(target)
    if (focus)
      requestAnimationFrame(() =>
        panel.current
          ?.querySelector<HTMLElement>('a, [data-panel-focus]')
          ?.focus()
      )
  }
  useEffect(() => {
    if (!preview) return
    function escape(e: KeyboardEvent) {
      if (e.key === 'Escape') {
        e.preventDefault()
        cancel()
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
  useEffect(() => () => window.clearTimeout(timer.current), [isMobile])
  const setOpen = (v: boolean) => {
    close()
    if (v && preview && section !== current && section)
      void navigate({ to: section.items[0]?.url ?? section.paths[0] })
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

export function SectionSidebar({ drawer = false }: { drawer?: boolean } = {}) {
  const { isMobile, setOpenMobile } = useSidebar()
  const { active } = useOrganisation()
  const { pathname, search } = useLocation()
  const staff = useMe().data?.staff
  const { section, open, setOpen, preview, leave, cancel, close, panel } =
    useSectionPanel()
  if (isMobile !== drawer || (!drawer && (!section || (!open && !preview))))
    return null
  const customize = section?.title === 'Customize'
  const support = section?.title === 'Support'
  const title = support ? 'Requests' : (section?.title ?? 'Pages')
  const Tag = support ? 'aside' : 'nav'
  const items =
    section?.items ??
    sidebarData.navGroups.flatMap((group) =>
      group.items.flatMap((item) =>
        item.url && !item.menu && (!item.staffOnly || staff) ? [item] : []
      )
    )
  function select() {
    close()
    if (drawer) setOpenMobile(false)
  }
  return (
    <Tag
      aria-label={title}
      ref={panel}
      id='section-panel'
      onPointerEnter={cancel}
      onPointerLeave={leave}
      onFocus={cancel}
      onBlur={leave}
      className={
        drawer
          ? 'flex min-w-0 flex-1 flex-col gap-1 overflow-y-auto rounded-s-[20px] bg-background px-2 pt-[18px] pb-[14px]'
          : 'my-2 flex h-[calc(100svh-16px)] w-[258px] shrink-0 flex-col gap-1 overflow-y-auto rounded-s-[20px] bg-background px-2 py-1'
      }
    >
      <div className='flex h-11 shrink-0 items-center gap-0.5 ps-2'>
        <h2 className='me-auto text-sm font-semibold whitespace-nowrap text-strong'>
          {title}
        </h2>
        {!drawer && (
          <HeadButton
            label={
              support
                ? open
                  ? 'Collapse support sidebar'
                  : 'Pin support sidebar'
                : `${open ? 'Hide' : 'Pin'} ${title}`
            }
            onClick={() => setOpen(!open)}
          >
            <PanelLeft />
          </HeadButton>
        )}
      </div>
      {customize && (
        <>
          <Link
            to='/customize'
            onClick={select}
            activeOptions={{ exact: true, explicitUndefined: true }}
            search={{ section: undefined }}
            className='flex h-9 items-center gap-2 rounded-lg px-2 text-sm hover:bg-muted aria-[current=page]:bg-muted'
          >
            <Plug size={16} />
            Plugins
          </Link>
          {(
            [
              [Sparkles, 'Skills'],
              [WandSparkles, 'Skill workshop'],
            ] as const
          ).map(([Icon, label]) => (
            <span
              key={label}
              aria-disabled='true'
              className='flex h-9 items-center gap-2 px-2 text-sm text-muted-foreground'
            >
              <Icon size={16} />
              {label}
            </span>
          ))}
          <Link
            to='/customize'
            search={{ section: 'templates' }}
            onClick={select}
            className='flex h-9 items-center gap-2 rounded-lg px-2 text-sm hover:bg-muted aria-current:bg-muted'
          >
            <LayoutTemplate size={16} />
            Templates
          </Link>
        </>
      )}
      {support && active && (
        <Requests
          key={active.id}
          account={active.id}
          ticket={
            pathname === '/support' &&
            'ticket' in search &&
            typeof search.ticket === 'string'
              ? search.ticket
              : undefined
          }
          onSelect={select}
        />
      )}
      {items.map((item) => (
        <Link
          key={item.url as string}
          to={item.url}
          onClick={select}
          search={
            section?.title === 'People' && sectionOf(pathname) === section
              ? true
              : undefined
          }
          activeOptions={{ exact: true, includeSearch: false }}
          className='flex h-9 shrink-0 items-center gap-2 rounded-md px-2 text-sm text-sidebar-foreground outline-hidden hover:bg-sidebar-accent focus-visible:ring-2 focus-visible:ring-sidebar-ring aria-[current=page]:bg-sidebar-accent aria-[current=page]:font-medium aria-[current=page]:text-strong [&>svg]:size-4 [&>svg]:shrink-0'
        >
          {item.icon && <item.icon />}
          {item.title}
        </Link>
      ))}
      {drawer && <PilotInbox />}
      {section?.title === 'Settings' && <SignOut />}
    </Tag>
  )
}

export function SectionTabs() {
  const section = useSection()
  const phone = usePhoneHeader()
  if (!phone || !section?.items.length) return null
  return (
    <nav
      aria-label={section.title}
      className={
        section.title === 'People'
          ? 'mb-4 grid grid-cols-2 border-b'
          : 'mb-3 flex flex-wrap items-center gap-1'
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
