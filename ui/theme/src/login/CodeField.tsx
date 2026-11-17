import { OTPInput, REGEXP_ONLY_DIGITS, type SlotProps } from 'input-otp'

// A one-time code as boxes (Stripe, Vercel, Linear), split in two halves.
// Behind the boxes is one real field (input-otp), so paste, phone autofill
// (autocomplete one-time-code), password managers and screen readers see a
// single code field. With `submitWhenFull`, the form sends itself when the
// last digit is in, as Google, Microsoft and GitHub do; the button stays for
// people who type and then look.
export function CodeField({
  id,
  name,
  label,
  length = 6,
  invalid = false,
  describedBy,
  submitWhenFull = false,
}: {
  id: string
  name: string
  label: string
  length?: number
  invalid?: boolean
  describedBy?: string
  submitWhenFull?: boolean
}) {
  const half = Math.ceil(length / 2)

  return (
    <div className='flex flex-col gap-1.5'>
      <label htmlFor={id} className='text-sm font-medium'>
        {label}
      </label>
      <OTPInput
        id={id}
        name={name}
        maxLength={length}
        pattern={REGEXP_ONLY_DIGITS}
        inputMode='numeric'
        autoComplete='one-time-code'
        autoFocus
        required
        aria-invalid={invalid}
        aria-describedby={describedBy}
        containerClassName='flex items-center justify-between gap-2 has-disabled:opacity-50'
        onComplete={(_: string) => {
          if (!submitWhenFull) return
          const form = document.getElementById(id)?.closest('form')
          if (form?.checkValidity()) form.requestSubmit()
        }}
        render={({ slots }) => (
          <>
            <Group slots={slots.slice(0, half)} invalid={invalid} />
            <span aria-hidden className='h-px w-3 shrink-0 bg-border' />
            <Group slots={slots.slice(half)} invalid={invalid} />
          </>
        )}
      />
    </div>
  )
}

function Group({ slots, invalid }: { slots: SlotProps[]; invalid: boolean }) {
  return (
    <div className='flex flex-1'>
      {slots.map((s, i) => (
        <Slot key={i} {...s} invalid={invalid} />
      ))}
    </div>
  )
}

function Slot({
  char,
  hasFakeCaret,
  isActive,
  invalid,
}: SlotProps & { invalid: boolean }) {
  return (
    <div
      data-active={isActive}
      aria-invalid={invalid}
      className='relative flex h-12 min-w-0 flex-1 items-center justify-center border-y border-r border-input font-mono text-xl shadow-xs transition-[color,box-shadow] first:rounded-l-md first:border-l last:rounded-r-md aria-invalid:border-destructive data-[active=true]:z-10 data-[active=true]:border-ring data-[active=true]:ring-[3px] data-[active=true]:ring-ring/50 dark:bg-input/30'
    >
      {char}
      {hasFakeCaret && (
        <div className='pointer-events-none absolute inset-0 flex items-center justify-center'>
          <div className='animate-caret-blink h-5 w-px bg-foreground' />
        </div>
      )}
    </div>
  )
}
