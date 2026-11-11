import { toast } from 'sonner'
import type { Role } from '@/lib/console-api'
import { useSetRole } from '@/lib/team-api'
import { Label } from '@/components/ui/label'

const choices: { value: Role; label: string; says: string }[] = [
  { value: 'member', label: 'Member', says: 'Opens the agents they are on.' },
  {
    value: 'admin',
    label: 'Admin',
    says: 'Also invites people and sets agent lists.',
  },
  {
    value: 'owner',
    label: 'Owner',
    says: 'Also billing, roles and closing the account.',
  },
]

// Only an Owner sees this. The Worker checks again.
export function RoleControl({
  accountId,
  uid,
  name,
  role,
}: {
  accountId: string
  uid: string
  name: string
  role: Role
}) {
  const setRole = useSetRole()
  const id = `role-${uid}`
  return (
    <div className='space-y-1 pt-2'>
      <Label htmlFor={id}>Role</Label>
      <select
        id={id}
        className='block w-full rounded-md border bg-background p-2 text-sm'
        value={role}
        disabled={setRole.isPending}
        onChange={async (e) => {
          const next = e.target.value as Role
          try {
            await setRole.mutateAsync({ accountId, uid, role: next })
            toast(
              `${name} is now ${choices.find((c) => c.value === next)?.label}`
            )
          } catch {
            /* Error is shown below. */
          }
        }}
      >
        {choices.map((c) => (
          <option key={c.value} value={c.value}>
            {c.label}: {c.says}
          </option>
        ))}
      </select>
      {setRole.error && (
        <p role='alert' className='text-sm text-destructive'>
          {setRole.error.message}
        </p>
      )}
    </div>
  )
}
