import { useState } from 'react'
import {
  type StaffAccount,
  useAccountSearch,
  useStaffAccount,
} from '@/lib/staff-api'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { QueryView } from '@/components/page'

// Citadel: find a customer account and read its card. Read only; the
// Worker checks the staff role on every call.
export function AccountSearch() {
  const [q, setQ] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const search = useAccountSearch(q)
  return (
    <section className='space-y-4'>
      <form
        className='flex max-w-xl items-end gap-2'
        onSubmit={(e) => {
          e.preventDefault()
          const f = new FormData(e.currentTarget)
          setOpen(null)
          setQ(String(f.get('q') ?? '').trim())
        }}
      >
        <div className='flex-1 space-y-1'>
          <Label htmlFor='staff-q'>Find an account</Label>
          <Input
            id='staff-q'
            name='q'
            placeholder='Account ID, box ID, email or name'
          />
        </div>
        <Button type='submit'>Find</Button>
      </form>
      {q.length >= 2 && (
        <QueryView query={search} what='The search'>
          {(r) => (
            <div className='space-y-2'>
              {r.accounts.length === 0 && (
                <p className='text-muted-foreground'>No account found.</p>
              )}
              {!r.complete && (
                <p className='text-muted-foreground'>
                  There are too many accounts to look in all of them by email.
                  Use the account ID or the box ID.
                </p>
              )}
              <div className='flex flex-wrap gap-2'>
                {r.accounts.map((a) => (
                  <Button
                    key={a.id}
                    variant={open === a.id ? 'default' : 'outline'}
                    onClick={() => setOpen(a.id)}
                  >
                    {a.name} <span className='font-mono text-xs'>{a.id}</span>
                  </Button>
                ))}
              </div>
            </div>
          )}
        </QueryView>
      )}
      {open && <AccountCard id={open} />}
    </section>
  )
}

function AccountCard({ id }: { id: string }) {
  const account = useStaffAccount(id)
  return (
    <QueryView query={account} what='The account'>
      {(a) => <Card a={a} />}
    </QueryView>
  )
}

const day = (ms: number) => new Date(ms).toISOString().slice(0, 10)

function Card({ a }: { a: StaffAccount }) {
  return (
    <article
      aria-label={`Account ${a.account.id}`}
      className='space-y-5 rounded-xl border p-5'
    >
      <h2 className='text-lg font-semibold'>
        {a.account.name}{' '}
        <span className='font-mono text-sm text-muted-foreground'>
          {a.account.id}
        </span>
      </h2>
      <Part title='People'>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Email</TableHead>
              <TableHead>Role</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {a.members.map((m) => (
              <TableRow key={m.uid}>
                <TableCell>{m.name}</TableCell>
                <TableCell>{m.email}</TableCell>
                <TableCell>
                  <Badge variant='outline'>{m.role}</Badge>
                </TableCell>
              </TableRow>
            ))}
            {a.invitations.map((i) => (
              <TableRow key={i.id}>
                <TableCell className='text-muted-foreground'>Invited</TableCell>
                <TableCell>{i.email}</TableCell>
                <TableCell>
                  <Badge variant='outline'>invite open</Badge>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Part>
      <Part title='Boxes'>
        {a.boxes.length === 0 ? (
          <Empty>No boxes.</Empty>
        ) : (
          <ul className='space-y-1'>
            {a.boxes.map((b) => (
              <li key={b.id}>
                <span className='font-mono text-xs'>{b.id}</span> {b.label}{' '}
                <span className='text-muted-foreground'>
                  {b.status ?? 'no status'}
                  {b.version ? `, ${b.version}` : ''}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Part>
      <Part title='Orders'>
        {a.orders.length === 0 ? (
          <Empty>No orders.</Empty>
        ) : (
          <ul className='space-y-1'>
            {a.orders.map((o) => (
              <li key={o.id}>
                {o.sku} {o.agent_name ?? ''}{' '}
                <span className='text-muted-foreground'>
                  {day(o.created_at)}, {o.paid_at ? 'paid' : 'not paid'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Part>
      <Part title='Activity'>
        {a.activity.length === 0 ? (
          <Empty>No activity.</Empty>
        ) : (
          <ul className='space-y-1'>
            {a.activity.map((e, n) => (
              <li key={n}>
                {day(e.at)} <code>{e.action}</code> {e.target}
              </li>
            ))}
          </ul>
        )}
      </Part>
    </article>
  )
}

function Part({
  title,
  children,
}: {
  title: string
  children: React.ReactNode
}) {
  return (
    <div className='space-y-2'>
      <h3 className='font-medium'>{title}</h3>
      {children}
    </div>
  )
}

function Empty({ children }: { children: React.ReactNode }) {
  return <p className='text-muted-foreground'>{children}</p>
}
