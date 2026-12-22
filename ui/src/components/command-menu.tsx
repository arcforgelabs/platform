import { useState } from 'react'
import { useNavigate } from '@tanstack/react-router'
import { Command } from 'cmdk'
import { Laptop, Moon, Search, Sun } from 'lucide-react'
import { useMe } from '@/lib/api'
import { useSearch } from '@/context/search-provider'
import { useTheme } from '@/context/theme-provider'
import { Dialog, DialogContent, DialogTitle } from '@/components/ui/dialog'
import { sidebarData } from './layout/data/sidebar-data'

export function CommandMenu() {
  const { open, setOpen } = useSearch()
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent
        showCloseButton={false}
        aria-describedby={undefined}
        className='block overflow-hidden rounded-[20px] border-0 bg-muted p-0 shadow-2xl sm:max-w-[min(740px,calc(100vw-2rem))] dark:bg-[#1f2025]'
      >
        <DialogTitle className='sr-only'>Search</DialogTitle>
        <Palette close={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  )
}

function Palette({ close }: { close: () => void }) {
  const navigate = useNavigate()
  const { setMode } = useTheme()
  const staff = useMe().data?.staff === true
  const [query, setQuery] = useState('')
  const words = query.trim().toLowerCase().split(/\s+/)
  const matches = (value: string) =>
    words.every((word) => value.toLowerCase().includes(word))
  const seen = new Set<string>()
  const pages = [
    ...sidebarData.navGroups.flatMap((group) =>
      group.items.flatMap((item) => item.items ?? [item])
    ),
    ...sidebarData.sections
      .filter((section) => staff || !section.staffOnly)
      .flatMap((section) => section.items),
  ]
    .filter((item) => {
      if (
        !item.url ||
        item.menu ||
        (item.staffOnly && !staff) ||
        seen.has(item.url)
      )
        return false
      seen.add(item.url)
      return true
    })
    .map((item) => ({
      ...item,
      title: item.url === '/settings/agents' ? 'Agent settings' : item.title,
      detail: item.url === '/team' ? 'Members and computer access' : undefined,
    }))
    .filter((item) => matches([item.title, item.detail, item.url].join(' ')))
  const themes = (
    [
      { title: 'Light', mode: 'light', icon: Sun },
      { title: 'Dark', mode: 'dark', icon: Moon },
      { title: 'System', mode: 'system', icon: Laptop },
    ] as const
  ).filter((item) => matches('Theme ' + item.title))
  const row =
    'flex min-h-10 cursor-pointer items-center gap-3 rounded-[12px] px-3 py-2 text-sm font-[450] outline-none data-[selected=true]:bg-black/5 dark:data-[selected=true]:bg-white/5 [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:text-muted-foreground/75'
  return (
    <Command label='Search' shouldFilter={false} loop>
      <div className='flex h-[min(492px,calc(100dvh-7rem))] flex-col overflow-hidden rounded-[20px] bg-popover dark:bg-[#26272c] dark:text-zinc-200'>
        <Command.Input
          autoFocus
          placeholder='Search…'
          value={query}
          onValueChange={setQuery}
          className='h-[50px] w-full shrink-0 border-b border-black/10 bg-transparent px-[18px] text-base outline-none placeholder:text-muted-foreground sm:text-sm'
        />
        <Command.List className='min-h-0 flex-1 [scrollbar-width:thin] [scrollbar-gutter:stable] overflow-y-auto overscroll-contain p-2'>
          {pages.length > 0 && (
            <Command.Group
              heading={<Heading title='Navigation' count={pages.length} />}
            >
              {pages.map(({ url, title, icon: Icon, detail }) => (
                <Command.Item
                  key={url}
                  value={url}
                  className={row}
                  onSelect={() => {
                    close()
                    void navigate({ to: url })
                  }}
                >
                  {Icon && <Icon aria-hidden />}
                  <span>
                    {title}
                    {detail && (
                      <span className='block text-xs font-normal text-muted-foreground'>
                        {detail}
                      </span>
                    )}
                  </span>
                </Command.Item>
              ))}
            </Command.Group>
          )}
          {themes.length > 0 && (
            <Command.Group
              heading={<Heading title='Theme' count={themes.length} />}
            >
              {themes.map(({ mode, title, icon: Icon }) => (
                <Command.Item
                  key={mode}
                  value={mode}
                  className={row}
                  onSelect={() => {
                    close()
                    setMode(mode)
                  }}
                >
                  <Icon aria-hidden />
                  <span>{title}</span>
                </Command.Item>
              ))}
            </Command.Group>
          )}
          <Command.Empty className='py-10 text-center text-sm text-muted-foreground'>
            No results found.
          </Command.Empty>
        </Command.List>
      </div>
      <div className='flex h-10 items-center justify-between px-2 text-xs text-muted-foreground'>
        <span className='flex items-center gap-1.5 rounded-lg bg-black/5 px-2 py-1.5 dark:bg-white/5'>
          <Search className='size-3.5' />
          Search
        </span>
        <div className='hidden items-center gap-2 pe-2 text-[11px] sm:flex [&_kbd]:rounded-full [&_kbd]:border [&_kbd]:border-current/20 [&_kbd]:px-2 [&_kbd]:font-sans'>
          <kbd>↑ ↓</kbd> navigate <kbd>↵</kbd> select <kbd>Esc</kbd> close
        </div>
        <button type='button' className='px-3 py-2 sm:hidden' onClick={close}>
          Close
        </button>
      </div>
    </Command>
  )
}

function Heading({ title, count }: { title: string; count: number }) {
  return (
    <span className='flex items-center justify-between px-2.5 py-1 text-[11px] font-semibold text-muted-foreground uppercase'>
      <span>{title}</span>
      <span className='tabular-nums'>{count}</span>
    </span>
  )
}
