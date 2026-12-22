import { useRef, useState } from 'react'
import { Search, X } from 'lucide-react'
import { createPortal } from 'react-dom'
import { cn } from '@/lib/utils'
import { useIsMobile } from '@/hooks/use-mobile'
import { Input } from '@/components/ui/input'
import { EmptyState } from '@/components/empty-state'
import { useHeaderActionsSlot } from '@/components/layout/header-actions'

type CollectionToolbarProps = {
  status: React.ReactNode
  search: string
  onSearch: (value: string) => void
  label: string
  placeholder?: string
  /** The view switch, beside the search. */
  children?: React.ReactNode
  /** The page's main action. On a phone it moves to the header pill. */
  action?: React.ReactNode
}

export function CollectionToolbar({
  status,
  search,
  onSearch,
  label,
  placeholder,
  children,
  action,
}: CollectionToolbarProps) {
  const slot = useHeaderActionsSlot()
  const phone = useIsMobile()
  const inHeader = phone && slot !== null
  const [expanded, setExpanded] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const active = expanded || !!search
  function closeSearch() {
    onSearch('')
    setExpanded(false)
    trigger.current?.focus()
  }
  return (
    <div className='@container mb-4'>
      <div className='flex flex-wrap items-center gap-2'>
        {status}
        <div
          className={cn(
            'relative min-w-0 rounded-lg transition-[width] duration-200 ease-out motion-reduce:transition-none',
            active
              ? 'w-72 max-w-[calc(100%-28rem)] @max-[42rem]:order-last @max-[42rem]:w-full @max-[42rem]:max-w-none'
              : 'w-9 pointer-coarse:w-11'
          )}
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget) && !search)
              setExpanded(false)
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape' && active) {
              event.preventDefault()
              closeSearch()
            }
          }}
        >
          <Input
            ref={field}
            type='search'
            aria-label={label}
            placeholder={placeholder ?? label}
            value={search}
            onChange={(e) => onSearch(e.target.value)}
            tabIndex={active ? 0 : -1}
            aria-hidden={!active}
            className={cn(
              'h-9 px-9 focus-visible:ring-1 pointer-coarse:px-11 [&::-webkit-search-cancel-button]:hidden',
              !active && 'pointer-events-none opacity-0'
            )}
          />
          <button
            type='button'
            ref={trigger}
            aria-label='Search agents'
            title='Search agents'
            aria-expanded={active}
            tabIndex={active ? -1 : 0}
            className={cn(
              'absolute inset-s-0 top-0 flex h-full w-9 items-center justify-center rounded-lg text-muted-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:w-11',
              active
                ? 'pointer-events-none'
                : 'hover:bg-accent hover:text-foreground'
            )}
            onClick={() => {
              setExpanded(true)
              requestAnimationFrame(() => field.current?.focus())
            }}
          >
            <Search className='size-4' />
          </button>
          {active && (
            <button
              type='button'
              aria-label='Close search'
              onClick={closeSearch}
              className='absolute inset-e-0 top-0 flex h-full w-9 items-center justify-center rounded-lg text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring pointer-coarse:w-11'
            >
              <X className='size-4' />
            </button>
          )}
        </div>
        {(children || (action && !inHeader)) && (
          <div className='ms-auto flex items-center gap-2'>
            {children}
            {!inHeader && action}
          </div>
        )}
        {inHeader && action && createPortal(action, slot)}
      </div>
    </div>
  )
}

// One message for a search with no results.
export function NoMatch({ search }: { search: string }) {
  return (
    <EmptyState item='ghost' title={`Nothing matches “${search.trim()}”`}>
      Try another word.
    </EmptyState>
  )
}
