import { Search } from 'lucide-react'
import { Input } from '@/components/ui/input'

type CollectionToolbarProps = {
  search: string
  onSearch: (value: string) => void
  label: string
  children?: React.ReactNode
}

// One row: search first, then the view switch and the page's main action at
// the end (the OpenClaw Enterprise console's collection toolbar).
export function CollectionToolbar({
  search,
  onSearch,
  label,
  children,
}: CollectionToolbarProps) {
  return (
    <div className='mb-4 flex flex-wrap items-center gap-3'>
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
      {children && (
        <div className='ms-auto flex items-center gap-2'>{children}</div>
      )}
    </div>
  )
}

// One message for a search with no results.
export function NoMatch({ search }: { search: string }) {
  return (
    <div className='rounded-xl border border-dashed p-8 text-center text-muted-foreground'>
      Nothing matches “{search.trim()}”.
    </div>
  )
}
