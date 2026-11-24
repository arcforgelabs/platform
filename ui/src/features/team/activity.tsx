import { useQuery } from '@tanstack/react-query'
import { demo, getJson } from '@/lib/api'
import { Badge } from '@/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { QueryView } from '@/components/page'

// The account's last changes (worker/routes/activity.ts), for Owners and
// Admins. A change made by Arc Forge staff is marked "Arc Forge support".
export type ActivityRow = {
  at: number
  action: string
  target: string
  by: string
  staff: boolean
}

const LABELS: Record<string, string> = {
  'member.invite': 'Invited',
  'member.invite.cancel': 'Cancelled an invite',
  'member.invite.resend': 'Resent an invite',
  'member.remove': 'Removed',
  'role.set': 'Changed a role',
  'signin.rule.set': 'Changed two-step sign-in',
  'order.create': 'Ordered a box',
  'order.adopt': 'Linked a purchase',
  'grant.set': 'Gave a price',
  'grant.remove': 'Took back a price',
  'billing.portal': 'Opened billing',
  'topup.create': 'Bought credits',
  'backup.import': 'Imported a backup',
  'support.grant': 'Let support onto a box',
  'support.end': 'Ended support on a box',
}

// A long id (an order's UUID) shows its first 8 characters; the full id is
// in the audit log. Box names (c235hc) and emails stay as they are.
function short(target: string) {
  return /^[0-9a-f]{8}-[0-9a-f-]{27}$/i.test(target)
    ? target.slice(0, 8)
    : target
}

export function Activity({ account }: { account: string }) {
  const query = useQuery({
    queryKey: ['activity', account],
    enabled: !demo,
    queryFn: async () =>
      (
        await getJson<{ activity: ActivityRow[] }>(
          `/api/accounts/${account}/activity`
        )
      ).activity,
  })
  // The list is extra: if it cannot load, the Team page stays as it is.
  if (demo || query.isError) return null
  return (
    <section className='mt-8 space-y-3'>
      <h2 className='font-semibold text-strong'>Activity</h2>
      <QueryView query={query} what='The activity list'>
        {(rows) =>
          rows.length === 0 ? (
            <p className='text-muted-foreground'>No changes yet.</p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Who</TableHead>
                  <TableHead>What</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r, n) => (
                  <TableRow key={n}>
                    <TableCell className='whitespace-nowrap text-muted-foreground'>
                      {new Date(r.at).toLocaleString(undefined, {
                        dateStyle: 'medium',
                        timeStyle: 'short',
                      })}
                    </TableCell>
                    <TableCell>
                      {r.staff ? <Badge variant='outline'>{r.by}</Badge> : r.by}
                    </TableCell>
                    <TableCell>
                      {LABELS[r.action] ?? r.action}{' '}
                      <span className='font-mono text-xs text-muted-foreground'>
                        {short(r.target)}
                      </span>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )
        }
      </QueryView>
    </section>
  )
}
