import { useState } from 'react'
import { ApiError, demo } from '@/lib/api'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Header } from '@/components/layout/header'
import { HeaderActionsSlot } from '@/components/layout/header-actions'
import { Main } from '@/components/layout/main'

type PageProps = {
  title: string
  description?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
}

export function Page({ title, description, actions, children }: PageProps) {
  const [slot, setSlot] = useState<HTMLDivElement | null>(null)
  return (
    <>
      {/* The account menu and theme live in the sidebar, once. */}
      <Header title={title} actionsRef={setSlot} />
      <Main>
        <div className='mb-4 flex flex-wrap items-end justify-between gap-4 md:mb-6'>
          <div className='min-w-0'>
            <div className='flex items-center gap-2'>
              {/* Phones show the title in the header; it stays for screen readers. */}
              <h1 className='text-2xl font-semibold tracking-tight max-md:sr-only'>
                {title}
              </h1>
              {demo && <Badge variant='outline'>Demo data</Badge>}
            </div>
            {description && (
              <p className='text-muted-foreground max-md:text-sm'>
                {description}
              </p>
            )}
          </div>
          {actions && <div className='flex gap-2'>{actions}</div>}
        </div>
        <HeaderActionsSlot value={slot}>{children}</HeaderActionsSlot>
      </Main>
    </>
  )
}

type QueryViewProps<T> = {
  query: { data: T | undefined; isPending: boolean; error: Error | null }
  what: string
  children: (data: T) => React.ReactNode
}

// Shows the loading, not-connected and error states that every page shares.
export function QueryView<T>({ query, what, children }: QueryViewProps<T>) {
  if (query.isPending) return <Skeleton className='h-64 rounded-xl' />
  if (query.error instanceof ApiError && query.error.status === 404)
    return (
      <div className='rounded-xl border border-dashed p-8 text-center text-muted-foreground'>
        {what} is not connected yet. It comes in a later release.
      </div>
    )
  if (query.error || query.data === undefined)
    return (
      <p role='alert' className='text-destructive'>
        {what} did not load. Reload the page to try again.
      </p>
    )
  return <>{children(query.data)}</>
}
