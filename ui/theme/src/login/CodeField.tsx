import { useRef } from 'react'

// A one-time code as one plain field. Password managers (Bitwarden, 1Password)
// and phone autofill write the code into the field's value and send input
// events. A React-controlled field behind drawn boxes (input-otp) can drop a
// value written that way, so Bitwarden's fill did nothing (Samuel, 24 Nov
// 2026). This field is not controlled: what is written stays, and the form
// sends it. With `submitWhenFull`, the form sends itself when the code is
// complete, as Google, Microsoft and GitHub do; the button stays for people
// who type and then look.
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
  const ref = useRef<HTMLInputElement>(null)

  function onInput() {
    const el = ref.current
    if (!el) return
    // Keep digits only, so a pasted "123 456" or "123-456" still works.
    const digits = el.value.replace(/\D/g, '').slice(0, length)
    if (digits !== el.value) el.value = digits
    if (!submitWhenFull || digits.length !== length) return
    const form = el.form
    if (form?.checkValidity()) form.requestSubmit()
  }

  return (
    <div className='flex flex-col gap-1.5'>
      <label htmlFor={id} className='text-sm font-medium'>
        {label}
      </label>
      <input
        ref={ref}
        id={id}
        name={name}
        type='text'
        inputMode='numeric'
        autoComplete='one-time-code'
        pattern={`\\d{${length}}`}
        maxLength={length + 2}
        placeholder={'0'.repeat(length)}
        autoFocus
        required
        spellCheck={false}
        aria-invalid={invalid}
        aria-describedby={describedBy}
        onInput={onInput}
        className='h-12 w-full rounded-md border border-input bg-transparent px-3 text-center indent-[0.5em] font-mono text-2xl tracking-[0.5em] shadow-xs transition-[color,box-shadow] outline-none placeholder:text-muted-foreground/40 focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 aria-invalid:border-destructive dark:bg-input/30'
      />
    </div>
  )
}
