import { useState } from 'react'
import { demo } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Skeleton } from '@/components/ui/skeleton'
import { Header } from '@/components/layout/header'
import { HeaderActionsSlot } from '@/components/layout/header-actions'
import { Main } from '@/components/layout/main'

type PageProps = {
  title: string
  fluid?: boolean
  mobileTitle?: string
  titleContext?: React.ReactNode
  description?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
}

export function Page({
  title,
  fluid,
  mobileTitle,
  titleContext,
  description,
  actions,
  children,
}: PageProps) {
  const [slot, setSlot] = useState<HTMLDivElement | null>(null)
  return (
    <>
      {/* The account menu and theme live in the sidebar, once. */}
      <Header title={mobileTitle ?? title} actionsRef={setSlot} />
      <Main fluid={fluid}>
        {/* A content page: title and content in one centred column, as the
            Blacksmith console's Usage & Billing. A page that is not
            connected yet: the title stays at the top left and the art sits
            in the middle (Samuel, 24 Nov 2026). */}
        <div className={cn(!fluid && 'mx-auto w-full max-w-5xl')}>
          <div className='mb-4 flex flex-wrap items-end justify-between gap-4'>
            <div className='min-w-0'>
              <div className='flex items-center gap-2'>
                {/* Phones show the title in the header; it stays for screen readers. */}
                <h1 className='text-xl font-normal tracking-tight text-strong max-md:sr-only'>
                  {title}
                </h1>
                {titleContext}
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
        </div>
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
  if (query.isPending) return <Skeleton className='h-64 rounded-lg' />
  if (query.error || query.data === undefined)
    return (
      <p role='alert' className='text-destructive'>
        {what} did not load. Reload the page to try again.
      </p>
    )
  return <>{children(query.data)}</>
}
