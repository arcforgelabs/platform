import { useId } from 'react'

export function SoonLabel({
  id,
  prominent = false,
}: {
  id?: string
  prominent?: boolean
}) {
  return (
    <span
      id={id}
      className={
        prominent
          ? 'inline-flex shrink-0 rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs font-semibold text-[color:var(--link-on-tint)]'
          : 'inline-flex shrink-0 rounded-md border bg-muted/40 px-1.5 py-0.5 text-xs font-normal text-muted-foreground'
      }
    >
      Coming soon
    </span>
  )
}

// A future action has no handler, link or form submission. Its name and
// availability are separate so assistive technology can announce both.
export function FutureAction({ children }: { children: string }) {
  return <FutureActions actions={[children]} />
}

// Planned capabilities only. Network and permission failures stay in their
// own error states. Each disabled action references one shared status.
export function FutureActions({ actions }: { actions: readonly string[] }) {
  const id = useId()
  if (!actions.length) return null
  return (
    <span
      role='group'
      aria-labelledby={id}
      className='inline-flex max-w-full flex-wrap items-center gap-x-3 gap-y-1.5 text-xs text-muted-foreground'
    >
      <SoonLabel id={id} />
      {actions.map((label) => (
        <button
          key={label}
          type='button'
          disabled
          aria-describedby={id}
          className='cursor-not-allowed font-medium'
        >
          {label}
        </button>
      ))}
    </span>
  )
}
