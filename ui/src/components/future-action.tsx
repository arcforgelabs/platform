import { useId } from 'react'

export function SoonLabel({ id }: { id?: string }) {
  return (
    <span
      id={id}
      className='inline-flex shrink-0 rounded-md border bg-muted/40 px-1.5 py-0.5 text-xs font-normal text-muted-foreground'
    >
      Coming soon
    </span>
  )
}

// A future action has no handler, link or form submission. Its name and
// availability are separate so assistive technology can announce both.
export function FutureAction({ children }: { children: string }) {
  const id = useId()
  return (
    <span className='inline-flex max-w-full flex-wrap items-center gap-2'>
      <button
        type='button'
        disabled
        aria-describedby={id}
        className='cursor-not-allowed rounded-md border px-3 py-1.5 text-sm text-muted-foreground'
      >
        {children}
      </button>
      <SoonLabel id={id} />
    </span>
  )
}
