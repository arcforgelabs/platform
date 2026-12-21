import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { demo, type Me, sendJson, useMe } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Go, Part, Row } from '../components/account'
import { useAccountFeatures } from '../components/account-features'

type Account = NonNullable<Me['accounts']>[number]

function useRenameOrg(account: Account) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: async ({
      name,
      expectedName,
    }: {
      name: string
      expectedName: string
    }) => {
      const saved = demo
        ? name
        : (
            await sendJson<{ name: string }>(
              'PUT',
              `/api/accounts/${account.id}/name`,
              { name, expectedName }
            )
          ).name
      client.setQueryData<Me>(['me'], (me) =>
        me
          ? {
              ...me,
              accounts: me.accounts?.map((a) =>
                a.id === account.id ? { ...a, name: saved } : a
              ),
            }
          : me
      )
      return saved
    },
    onSuccess: (saved) => toast.success(`Organisation renamed to ${saved}.`),
    onError: (e: Error) => {
      void client.invalidateQueries({ queryKey: ['me'] })
      toast.error(e.message)
    },
  })
}

// The organisation's name, apart from the person's own name (Samuel, 25 Nov
// 2026: the organisation shows the business name). The Owner and Admins
// rename it here, as in Slack, Linear and GitHub; a User sees it only.
export function OrgName() {
  const { data: me } = useMe()
  const accounts = me?.accounts
  if (!accounts?.length) return null
  return (
    <Part title={accounts.length === 1 ? 'Organisation' : 'Organisations'}>
      {accounts.map((account) => (
        <OrgNameRow key={account.id} account={account} />
      ))}
    </Part>
  )
}

function OrgNameRow({ account }: { account: Account }) {
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState(account.name)
  const [original, setOriginal] = useState(account.name)
  const rename = useRenameOrg(account)
  const plan = useAccountFeatures(account.id)?.plan
  const billing =
    useMe().data?.accounts?.[0]?.id === account.id && account.role === 'owner'
  const canRename = account.role === 'owner' || account.role === 'admin'
  return (
    <section aria-label={account.name}>
      {editing ? (
        <form
          className='flex flex-wrap items-center gap-2 py-3'
          onSubmit={(e) => {
            e.preventDefault()
            const name = draft.trim()
            if (!name || name === account.name) return setEditing(false)
            rename.mutate(
              { name, expectedName: original },
              { onSuccess: () => setEditing(false) }
            )
          }}
        >
          <Input
            autoFocus
            aria-label='Organisation name'
            value={draft}
            maxLength={60}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') setEditing(false)
            }}
            className='min-w-0 flex-1'
          />
          <Button type='submit' size='sm' disabled={rename.isPending}>
            {rename.isPending ? 'Please wait' : 'Save'}
          </Button>
          <Button
            type='button'
            size='sm'
            variant='ghost'
            onClick={() => setEditing(false)}
          >
            Cancel
          </Button>
        </form>
      ) : (
        <Row title={account.name} detail={`Organisation ID ${account.id}`}>
          {canRename && (
            <Button
              size='sm'
              variant='outline'
              onClick={() => {
                setOriginal(account.name)
                setDraft(account.name)
                setEditing(true)
              }}
            >
              Rename
            </Button>
          )}
        </Row>
      )}
      {(plan || billing) && (
        <Row title='Plan' detail={plan}>
          {billing && <Go href='/billing'>Billing</Go>}
        </Row>
      )}
      <Row title='Your role'>
        <span className='capitalize'>{account.role}</span>
      </Row>
    </section>
  )
}
