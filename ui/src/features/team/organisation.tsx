import { ChevronDown } from 'lucide-react'

type Organisation = { id: string; name: string }
export function OrganisationPicker({
  accounts,
  active,
  onChange,
}: {
  accounts: readonly Organisation[]
  active?: Organisation
  onChange: (id: string) => void
}) {
  if (!active && !accounts.length) return null
  if (accounts.length === 1 && active)
    return (
      <span className='max-w-48 truncate text-sm text-muted-foreground md:ms-2 md:border-s md:ps-4'>
        {active.name}
      </span>
    )
  return (
    <label className='relative inline-flex max-w-48 min-w-0 items-center text-sm text-muted-foreground md:ms-2 md:border-s md:ps-2'>
      <select
        aria-label='Organisation'
        className='h-9 max-w-full cursor-pointer appearance-none truncate rounded-lg bg-transparent ps-2 pe-8 font-medium hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring'
        value={active?.id ?? ''}
        onChange={(e) => onChange(e.target.value)}
      >
        {!active && (
          <option value='' disabled>
            Select organisation
          </option>
        )}
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </select>
      <ChevronDown
        aria-hidden
        className='pointer-events-none absolute end-3 size-4 text-muted-foreground'
      />
    </label>
  )
}
