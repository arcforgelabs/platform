import { useEffect, useRef } from 'react'
import { Check } from 'lucide-react'
import { cn } from '@/lib/utils'
import { Page } from '@/components/page'
import { ClawCard } from '@/features/claws/claw-card'

const STEPS = ['Name', 'Plan', 'Pay'] as const

export function AgentSetup({
  step,
  title,
  name,
  cardStatus,
  actions,
  editor,
  children,
  footer,
}: {
  step: (typeof STEPS)[number]
  title: string
  name?: string
  cardStatus?: string
  actions?: React.ReactNode
  editor?: {
    form: React.ReactNode
    control: React.ReactNode
    message: React.ReactNode
  }
  children?: React.ReactNode
  footer?: React.ReactNode
}) {
  const current = STEPS.indexOf(step)
  const heading = useRef<HTMLHeadingElement>(null)
  const previousStep = useRef(step)
  useEffect(() => {
    if (previousStep.current !== step) heading.current?.focus()
    previousStep.current = step
  }, [step])
  return (
    <Page
      title={title}
      titleRef={heading}
      actions={actions}
      contentClassName='sm:max-w-sm md:pt-4'
    >
      <nav className='mb-6 max-w-sm md:mb-8' aria-label='Agent setup progress'>
        <ol className='grid grid-cols-3 text-sm'>
          {STEPS.map((label, index) => (
            <li
              key={label}
              aria-current={label === step ? 'step' : undefined}
              className={cn(
                'relative flex justify-center text-muted-foreground',
                'not-last:after:absolute not-last:after:start-1/2 not-last:after:top-2.5 not-last:after:h-px not-last:after:w-full',
                index < current
                  ? 'after:bg-primary'
                  : 'after:bg-muted-foreground/40',
                label === step && 'font-medium text-strong'
              )}
            >
              <span className='flex flex-col items-center gap-2'>
                <span
                  aria-hidden
                  className={cn(
                    'relative z-10 grid size-5 place-items-center rounded-full border bg-background',
                    index < current &&
                      'border-primary bg-primary text-primary-foreground',
                    index === current && 'border-primary',
                    index > current && 'border-muted-foreground/60'
                  )}
                >
                  {index < current && <Check className='size-3' />}
                  {index === current && (
                    <span className='size-2 rounded-full bg-primary' />
                  )}
                </span>
                {label}
              </span>
            </li>
          ))}
        </ol>
      </nav>
      <div className='grid gap-4 md:gap-8'>
        {editor?.form}
        <div className='min-w-0 sm:w-60 sm:justify-self-center'>
          <ClawCard
            preview
            previewName={editor}
            claw={{
              name: 'agent-preview',
              label: name?.trim() || 'Your agent',
              url: '',
              status: cardStatus,
              appearance: {
                style: 'lobster',
                palette: 'crimson',
                mascot: 'lobster',
              },
            }}
          />
        </div>
        {!editor && children && <div className='min-w-0'>{children}</div>}
      </div>
      {footer}
    </Page>
  )
}
