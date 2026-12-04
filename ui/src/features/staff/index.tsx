import { useState } from 'react'
import { useMe } from '@/lib/api'
import {
  type Adopted,
  type Adoption,
  STEP_UP_NEEDED,
  stepUpHref,
  useAdopt,
  useAdoptions,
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
import { EmptyState } from '@/components/empty-state'
import { Page, QueryView } from '@/components/page'
import { AccountSearch } from './accounts'
import { BoxBuildRequests } from './box-build-requests'
import { SupportPeople } from './support'
import { StaffTickets } from './tickets'

// Staff only: build a box for a customer who paid outside the console, and
// link it to that Stripe subscription. The Worker checks the staff role
// again; this page only hides itself from others.
export function Staff() {
  const me = useMe()
  const adoptions = useAdoptions()
  if (me.data && !me.data.staff)
    return (
      <Page title='Staff'>
        <p className='text-muted-foreground'>
          This page is for Arc Forge staff.
        </p>
      </Page>
    )
  return (
    <Page
      title='Staff'
      description='Find customer accounts and manage requests for boxes.'
    >
      <div className='space-y-8'>
        <StaffTickets />
        <AccountSearch />
        {me.data?.staffRole === 'admin' && <BoxBuildRequests />}
        {me.data?.staffRole === 'admin' && <AdoptForm />}
        {me.data?.staffRole === 'admin' && <SupportPeople />}
        <QueryView query={adoptions} what='The list of linked purchases'>
          {(rows) => <AdoptionTable rows={rows} />}
        </QueryView>
      </div>
    </Page>
  )
}

function AdoptForm() {
  const adopt = useAdopt()
  const [kind, setKind] = useState<'new' | 'existing'>('new')
  const [done, setDone] = useState<Adopted | null>(null)
  const [error, setError] = useState('')
  return (
    <form
      className='max-w-xl space-y-4 rounded-lg border p-5'
      onSubmit={(e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        const v = (k: string) => String(f.get(k) ?? '').trim()
        const base = {
          subscription_id: v('subscription_id'),
          sku: v('sku'),
          agent_name: v('agent_name'),
        }
        setError('')
        adopt.mutate(
          kind === 'new'
            ? { ...base, email: v('email'), account_name: v('account_name') }
            : { ...base, account_id: v('account_id') },
          {
            onSuccess: setDone,
            onError: (err) => setError(err.message),
          }
        )
      }}
    >
      <h2 className='font-semibold'>Link a purchase</h2>
      <Field id='subscription_id' label='Stripe subscription ID' hint='sub_…' />
      <Field id='sku' label='Product' defaultValue='team' />
      <Field id='agent_name' label='Agent name' defaultValue='Reef' />
      <div className='flex gap-2' role='radiogroup' aria-label='Account'>
        <Button
          type='button'
          variant={kind === 'new' ? 'default' : 'outline'}
          aria-pressed={kind === 'new'}
          onClick={() => setKind('new')}
        >
          New customer
        </Button>
        <Button
          type='button'
          variant={kind === 'existing' ? 'default' : 'outline'}
          aria-pressed={kind === 'existing'}
          onClick={() => setKind('existing')}
        >
          Existing account
        </Button>
      </div>
      {kind === 'new' ? (
        <>
          <Field id='email' label='Customer email' type='email' />
          <Field id='account_name' label='Organisation name (the business)' />
          <p className='text-sm text-muted-foreground'>
            The customer gets a sign-in invite now. The box builds after they
            join.
          </p>
        </>
      ) : (
        <Field id='account_id' label='Account ID' hint='c…' />
      )}
      {error === STEP_UP_NEEDED ? (
        <p role='alert' className='text-sm'>
          This action needs your security key.{' '}
          <a
            className='underline'
            href={stepUpHref('/staff')}
            target='_blank'
            rel='noopener'
          >
            Confirm with your YubiKey
          </a>{' '}
          in the new tab, then come back and send this form again. The
          confirmation lasts 15 minutes.
        </p>
      ) : (
        error && (
          <p role='alert' className='text-destructive'>
            {error}
          </p>
        )
      )}
      <Button type='submit' disabled={adopt.isPending}>
        Link and build
      </Button>
      {done && <NextSteps done={done} />}
    </form>
  )
}

function Field({
  id,
  label,
  hint,
  type = 'text',
  defaultValue,
}: {
  id: string
  label: string
  hint?: string
  type?: string
  defaultValue?: string
}) {
  return (
    <div className='space-y-1'>
      <Label htmlFor={id}>{label}</Label>
      <Input
        id={id}
        name={id}
        type={type}
        placeholder={hint}
        defaultValue={defaultValue}
        required
      />
    </div>
  )
}

// The console key cannot write to Stripe, so these two values go in by
// hand in the Stripe dashboard. The runner builds only when both are set.
function NextSteps({ done }: { done: Adopted }) {
  return (
    <div role='status' className='space-y-2 rounded-lg bg-muted p-4 text-sm'>
      <p>
        Order <code>{done.order_id}</code> for account{' '}
        <code>{done.account_id}</code>. Now set in the Stripe dashboard:
      </p>
      <ul className='list-disc space-y-1 pl-5'>
        <li>
          Subscription <code>{done.stripe.subscription.id}</code>, metadata{' '}
          <code>order_id = {done.stripe.subscription.metadata.order_id}</code>
        </li>
        <li>
          Price <code>{done.stripe.price.id}</code>, metadata{' '}
          <code>sku = {done.stripe.price.metadata.sku}</code>
        </li>
      </ul>
    </div>
  )
}

function AdoptionTable({ rows }: { rows: Adoption[] }) {
  if (rows.length === 0)
    return <EmptyState item='key' title='No linked purchases yet' />
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Account</TableHead>
          <TableHead>Product</TableHead>
          <TableHead>Subscription</TableHead>
          <TableHead>Status</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={r.order_id}>
            <TableCell>{r.account_id}</TableCell>
            <TableCell>{r.sku}</TableCell>
            <TableCell className='font-mono text-xs'>
              {r.subscription_id}
            </TableCell>
            <TableCell>
              <Badge variant='outline'>{status(r)}</Badge>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

function status(r: Adoption): string {
  if (r.state === 'built') return `Built ${r.box_id ?? ''}`.trim()
  if (r.state === 'halted') return 'Halted'
  if (r.state === 'building') return 'Building'
  if (!r.owner_joined) return 'Waiting for the customer to join'
  return 'Waiting for the Stripe link'
}
