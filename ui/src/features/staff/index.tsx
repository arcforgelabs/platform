import { useState } from 'react'
import { Outlet } from '@tanstack/react-router'
import { useMe } from '@/lib/api'
import {
  type Adopted,
  type Adoption,
  HIGH_OUTCOME_UNKNOWN,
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
import { AccountSearch, ActionError } from './accounts'
import { BoxBuildRequests } from './box-build-requests'
import { SupportPeople } from './support'

export function StaffLayout() {
  const me = useMe()
  if (me.data?.staff) return <Outlet />

  return (
    <Page title='Staff'>
      <QueryView query={me} what='Your staff session'>
        {() => (
          <p className='text-muted-foreground'>
            This page is for Arc Forge staff.
          </p>
        )}
      </QueryView>
    </Page>
  )
}

export function StaffAccounts() {
  const admin = useMe().data?.staffRole === 'admin'
  return (
    <Page title='Accounts' fluid>
      <div className='space-y-8'>
        <AccountSearch />
        {admin && <SupportPeople />}
      </div>
    </Page>
  )
}

export function StaffProvisioning() {
  const admin = useMe().data?.staffRole === 'admin'
  const adoptions = useAdoptions()
  return (
    <Page title='Provisioning'>
      <div className='space-y-8'>
        {admin && <BoxBuildRequests />}
        {admin && <AdoptForm />}
        <QueryView query={adoptions} what='The list of linked purchases'>
          {(rows) => <AdoptionTable rows={rows} />}
        </QueryView>
      </div>
    </Page>
  )
}

export function AdoptForm() {
  const adopt = useAdopt()
  const [kind, setKind] = useState<'new' | 'existing'>('new')
  const [done, setDone] = useState<Adopted | null>(null)
  const [error, setError] = useState('')
  return (
    <form
      className='max-w-xl space-y-4 rounded-lg border p-5'
      onSubmit={(e) => {
        e.preventDefault()
        if (error === HIGH_OUTCOME_UNKNOWN) return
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
      <ActionError error={error} />
      <Button
        type='submit'
        disabled={adopt.isPending || error === HIGH_OUTCOME_UNKNOWN}
      >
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
