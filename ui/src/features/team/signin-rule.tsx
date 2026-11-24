import { KeyRound, ShieldCheck, ShieldOff } from 'lucide-react'
import { toast } from 'sonner'
import type { SigninRule, Team } from '@/lib/console-api'
import { useSetSigninRule } from '@/lib/team-api'
import { cn } from '@/lib/utils'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'

const rules: {
  value: SigninRule
  label: string
  says: string
  icon: React.ElementType
}[] = [
  {
    value: 'none',
    label: 'Optional',
    says: 'Each person decides. We suggest it for Owners and Admins.',
    icon: ShieldOff,
  },
  {
    value: 'second-step',
    label: 'Required',
    says: 'Everyone uses a code app, passkey or security key after their password.',
    icon: ShieldCheck,
  },
  {
    value: 'security-key',
    label: 'Security key required',
    says: 'Everyone uses a passkey or security key. A code app is not enough.',
    icon: KeyRound,
  },
]

// Two-step sign-in for the whole team (was "Sign-in rule"; Samuel, 24 Nov
// 2026: the name did not say what it does). The Owner picks it; everyone
// else sees it. Keycloak enforces it for every member of the account. A
// person in more than one account gets the strictest choice of them all.
export function SigninRuleCard({ team }: { team: Team }) {
  const setRule = useSetSigninRule()
  const current = team.signinRule ?? 'none'
  const owner = !team.account || team.account.role === 'owner'
  const shown = rules.find((r) => r.value === current)!
  return (
    <section
      aria-labelledby='signin-rule'
      className='mb-6 space-y-4 rounded-xl border bg-card p-5'
    >
      <div>
        <h2 id='signin-rule' className='font-semibold text-strong'>
          Two-step sign-in for this team
        </h2>
        <p className='text-sm text-muted-foreground'>
          A second check after the password, for everyone on this team.{' '}
          {owner ? 'Only an Owner can change it.' : 'An Owner sets it.'}
        </p>
      </div>
      {owner ? (
        <RadioGroup
          aria-labelledby='signin-rule'
          value={current}
          disabled={setRule.isPending}
          className='grid gap-3 sm:grid-cols-3'
          onValueChange={async (next) => {
            try {
              await setRule.mutateAsync(next as SigninRule)
              toast(
                `Two-step sign-in: ${rules.find((r) => r.value === next)?.label}`
              )
            } catch {
              /* Error is shown below. */
            }
          }}
        >
          {rules.map((r) => {
            const on = r.value === current
            return (
              <Label
                key={r.value}
                htmlFor={`rule-${r.value}`}
                className={cn(
                  'flex cursor-pointer flex-col items-start gap-2 rounded-lg border p-3 font-normal transition-colors',
                  on
                    ? 'border-primary bg-primary/10 ring-1 ring-primary'
                    : 'hover:bg-muted/50'
                )}
              >
                <span className='flex w-full items-center justify-between gap-2'>
                  <r.icon
                    className={cn(
                      'size-4',
                      on ? 'text-primary' : 'text-muted-foreground'
                    )}
                  />
                  <RadioGroupItem id={`rule-${r.value}`} value={r.value} />
                </span>
                <span className='font-medium text-strong'>{r.label}</span>
                <span className='text-sm text-muted-foreground'>{r.says}</span>
              </Label>
            )
          })}
        </RadioGroup>
      ) : (
        <p className='flex items-center gap-2 text-sm'>
          <shown.icon className='size-4 text-primary' />
          <span className='font-medium text-strong'>{shown.label}.</span>
          <span className='text-muted-foreground'>{shown.says}</span>
        </p>
      )}
      {setRule.error && (
        <p role='alert' className='text-sm text-destructive'>
          {setRule.error.message}
        </p>
      )}
    </section>
  )
}
