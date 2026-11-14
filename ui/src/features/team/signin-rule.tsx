import { toast } from 'sonner'
import type { SigninRule, Team } from '@/lib/console-api'
import { useSetSigninRule } from '@/lib/team-api'
import { Label } from '@/components/ui/label'
import { RadioGroup, RadioGroupItem } from '@/components/ui/radio-group'

const rules: { value: SigninRule; label: string; says: string }[] = [
  {
    value: 'none',
    label: 'Each person chooses',
    says: 'A second step is optional. We suggest one to Owners and Admins.',
  },
  {
    value: 'second-step',
    label: 'Second step for everyone',
    says: 'A code app, passkey or security key at every sign-in. A person with none sets one up first.',
  },
  {
    value: 'security-key',
    label: 'Security key for everyone',
    says: 'A security key or passkey at every sign-in. A code app is not enough.',
  },
]

// The account's sign-in rule. The Owner picks it; everyone else sees it.
// Keycloak enforces it for every member of the account. A person in more
// than one account gets the strictest rule of them all.
export function SigninRuleCard({ team }: { team: Team }) {
  const setRule = useSetSigninRule()
  const current = team.signinRule ?? 'none'
  const owner = !team.account || team.account.role === 'owner'
  const shown = rules.find((r) => r.value === current)!
  return (
    <section
      aria-labelledby='signin-rule'
      className='mb-4 space-y-3 rounded-xl border bg-card p-4'
    >
      <div>
        <h2 id='signin-rule' className='font-medium'>
          Sign-in rule
        </h2>
        <p className='text-sm text-muted-foreground'>
          {owner
            ? 'How every person on this team signs in. Only an Owner can change it.'
            : `${shown.label}. ${shown.says}`}
        </p>
      </div>
      {owner && (
        <RadioGroup
          aria-labelledby='signin-rule'
          value={current}
          disabled={setRule.isPending}
          onValueChange={async (next) => {
            try {
              await setRule.mutateAsync(next as SigninRule)
              toast(
                `Sign-in rule: ${rules.find((r) => r.value === next)?.label}`
              )
            } catch {
              /* Error is shown below. */
            }
          }}
        >
          {rules.map((r) => (
            <div key={r.value} className='flex items-start gap-3'>
              <RadioGroupItem
                id={`rule-${r.value}`}
                value={r.value}
                className='mt-0.5'
              />
              <Label
                htmlFor={`rule-${r.value}`}
                className='block space-y-0.5 font-normal'
              >
                <span className='block font-medium'>{r.label}</span>
                <span className='block text-sm text-muted-foreground'>
                  {r.says}
                </span>
              </Label>
            </div>
          ))}
        </RadioGroup>
      )}
      {setRule.error && (
        <p role='alert' className='text-sm text-destructive'>
          {setRule.error.message}
        </p>
      )}
    </section>
  )
}
