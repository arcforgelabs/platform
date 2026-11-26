import { Search } from 'lucide-react'
import { createPortal } from 'react-dom'
import { cn } from '@/lib/utils'
import { useIsMobile } from '@/hooks/use-mobile'
import { Input } from '@/components/ui/input'
import { EmptyState } from '@/components/empty-state'
import { useHeaderActionsSlot } from '@/components/layout/header-actions'
import { soonProps, useSoon } from '@/components/soon-context'

type CollectionToolbarProps = {
  search: string
  onSearch: (value: string) => void
  label: string
  /** The view switch, beside the search. */
  children?: React.ReactNode
  /** The page's main action. On a phone it moves to the header pill. */
  action?: React.ReactNode
}

// One row: search first, then the view switch and the page's main action at
// the end (the OpenClaw Enterprise console's collection toolbar). On a phone
// the main action sits in the header pill, as in the OpenClaw Control UI.
export function CollectionToolbar({
  search,
  onSearch,
  label,
  children,
  action,
}: CollectionToolbarProps) {
  const slot = useHeaderActionsSlot()
  const phone = useIsMobile()
  const inHeader = phone && slot !== null
  // Nothing to search or add while the page is not connected yet.
  const soon = soonProps(useSoon())
  if (action && soon.className) action = <span {...soon}>{action}</span>
  return (
    <div
      {...soon}
      className={cn('mb-4 flex items-center gap-2 md:gap-3', soon.className)}
    >
      <div className='relative min-w-0 flex-1 sm:max-w-sm'>
        <Search
          aria-hidden
          className='pointer-events-none absolute inset-s-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground'
        />
        <Input
          type='search'
          aria-label={label}
          placeholder={label}
          value={search}
          onChange={(e) => onSearch(e.target.value)}
          className='ps-9'
        />
      </div>
      {(children || (action && !inHeader)) && (
        <div className='ms-auto flex items-center gap-2'>
          {children}
          {!inHeader && action}
        </div>
      )}
      {inHeader && action && createPortal(action, slot)}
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
