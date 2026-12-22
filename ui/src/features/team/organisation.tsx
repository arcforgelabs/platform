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
  const fixed = accounts.length === 1 && !!active
  return (
    <span className='relative inline-flex max-w-[min(52vw,18rem)] min-w-0 flex-col justify-center gap-0.5 text-start md:ms-2 md:flex-row md:items-center md:gap-2 md:border-s md:ps-4'>
      <span className='text-xs text-muted-foreground'>Organisation</span>
      <span className='relative inline-flex min-w-0 items-center gap-1.5 rounded-md text-sm font-medium text-strong focus-within:ring-2 focus-within:ring-ring'>
        <span aria-hidden={!fixed} className='truncate'>
          {active?.name ?? 'Select organisation'}
        </span>
        {!fixed && (
          <>
            <ChevronDown
              aria-hidden
              className='size-4 shrink-0 text-muted-foreground'
            />
            <select
              aria-label='Organisation'
              className='absolute inset-x-0 top-1/2 h-11 w-full -translate-y-1/2 cursor-pointer opacity-0 md:h-9'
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
          </>
        )}
      </span>
    </span>
  )
}
