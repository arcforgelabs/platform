import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { getJson, sendJson } from '@/lib/api'
import type { Team, TeamMember } from '@/lib/console-api'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
  DialogTrigger,
} from '@/components/ui/dialog'
import { FutureAction } from '@/components/future-action'
import { ComputerGrants, type Edit } from './computer-grants'

type Level = 'operate' | 'administer'
type Computer = {
  id: string
  label: string
  users: { uid: string; level: Level }[]
  blocked: string[]
}

type Change =
  | { kind: 'role'; role: 'admin' | 'member' }
  | { kind: 'remove' }
  | { kind: 'assignment'; edit: Edit }
  | {
      kind: 'computer'
      id: string
      level: Level | 'none' | 'blocked' | 'unblock'
    }

// A single confirmation maps to exactly one authorised Worker operation.
// Unblocking restores the underlying account defaults.
export function ManageAccess({
  account,
  member,
  uid,
}: {
  account: NonNullable<Team['account']>
  member: TeamMember
  uid: string
}) {
  const [open, setOpen] = useState(false)
  const [change, setChange] = useState<Change>()
  const client = useQueryClient()
  const base = '/api/accounts/' + account.id
  const boxes = useQuery({
    queryKey: ['team', 'computers', base],
    queryFn: () => getJson<{ boxes: Computer[] }>(base + '/boxes'),
    enabled: open && !account.versionedGrants,
    staleTime: 0,
    gcTime: 0,
    retry: false,
  })
  const save = useMutation({
    mutationFn: async (action: Change) => {
      const path = base + '/members/' + uid
      if (action.kind === 'assignment') {
        const saved = await sendJson<{
          grantRevision: string
          revocationPending: boolean
        }>('PUT', path + '/access', action.edit)
        if (
          !saved.grantRevision ||
          typeof saved.revocationPending !== 'boolean'
        )
          throw new Error('unconfirmed revocation')
        return saved
      }
      if (action.kind === 'remove') return sendJson('DELETE', path)
      if (action.kind === 'role')
        return sendJson('PUT', path + '/role', { role: action.role })
      const box = base + '/boxes/' + action.id
      if (action.level === 'blocked' || action.level === 'unblock')
        return sendJson(
          action.level === 'blocked' ? 'PUT' : 'DELETE',
          box + '/blocked/' + uid
        )
      const user = box + '/users/' + uid
      return action.level === 'none'
        ? sendJson('DELETE', user)
        : sendJson('PUT', user, { level: action.level })
    },
    onSuccess: (response, action) => {
      if (
        response &&
        typeof response === 'object' &&
        (('reconciliationPending' in response &&
          response.reconciliationPending) ||
          ('revocationPending' in response && response.revocationPending))
      ) {
        toast.warning('Change saved. Access updates are still pending.')
        setOpen(false)
        return
      }
      toast.success(
        action.kind === 'assignment'
          ? 'Computer access updated.'
          : action.kind === 'computer'
            ? 'Access saved. Gateway sync pending.'
            : action.kind === 'remove'
              ? 'Member removed. Gateway sync pending.'
              : 'Role updated. Gateway sync pending.'
      )
      setOpen(false)
    },
    onSettled: () => client.invalidateQueries({ queryKey: ['team'] }),
    retry: false,
  })
  const removing = change?.kind === 'remove'
  const ready =
    !boxes.isFetching &&
    !boxes.isError &&
    boxes.data?.boxes.every(
      (b) => Array.isArray(b.users) && Array.isArray(b.blocked)
    )
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (save.isPending) return
        setChange(undefined)
        save.reset()
        setOpen(next)
      }}
    >
      <DialogTrigger asChild>
        <Button
          className='justify-self-end'
          variant='outline'
          size='sm'
          aria-label={'Manage access for ' + member.name}
        >
          Manage access
        </Button>
      </DialogTrigger>
      <DialogContent className='top-[10dvh] max-h-[80dvh] translate-y-0 overflow-y-auto rounded-2xl'>
        <DialogHeader>
          <DialogTitle>
            {removing ? 'Remove member?' : 'Manage access'}
          </DialogTitle>
          <DialogDescription className='break-words'>
            {member.name} · {member.email} · {account.name}
          </DialogDescription>
        </DialogHeader>
        {removing ? (
          <p className='text-sm'>
            Remove {member.name} from this organisation and its computers?
          </p>
        ) : (
          <>
            <fieldset
              disabled={
                save.isPending ||
                account.role !== 'owner' ||
                change?.kind === 'computer' ||
                change?.kind === 'assignment'
              }
            >
              <legend className='mb-2 text-sm font-medium'>
                Organisation role
              </legend>
              <div className='inline-flex rounded-lg bg-muted p-1'>
                {(['member', 'admin'] as const).map((role) => {
                  const active =
                    (change?.kind === 'role' ? change.role : member.role) ===
                    role
                  return (
                    <button
                      type='button'
                      key={role}
                      className={
                        'rounded-md px-3 py-1 text-sm ' +
                        (active
                          ? 'bg-background font-semibold'
                          : 'text-muted-foreground')
                      }
                      aria-pressed={active}
                      onClick={() =>
                        setChange(
                          role === member.role
                            ? undefined
                            : { kind: 'role', role }
                        )
                      }
                    >
                      {role === 'admin' ? 'Admin' : 'Member'}
                    </button>
                  )
                })}
              </div>
              <p className='mt-2 text-xs text-muted-foreground'>
                {account.role === 'owner'
                  ? 'Admins can manage members and computer access.'
                  : 'Only owners can change organisation roles.'}
              </p>
            </fieldset>
            {account.versionedGrants ? (
              <ComputerGrants
                key={uid}
                path={base + '/members/' + uid + '/access'}
                change={change?.kind === 'assignment' ? change.edit : undefined}
                disabled={
                  save.isPending || change?.kind === 'role' || save.isError
                }
                onChange={(edit) =>
                  setChange(edit ? { kind: 'assignment', edit } : undefined)
                }
              />
            ) : (
              <fieldset disabled={save.isPending || change?.kind === 'role'}>
                <legend className='text-sm font-medium'>Computer access</legend>
                {!account.staffRoster && account.role === 'owner' && (
                  <FutureAction>Set access for future computers</FutureAction>
                )}
                <p className='my-2 text-xs text-muted-foreground'>
                  {account.staffRoster
                    ? 'Staff need an explicit computer assignment.'
                    : 'Customer accounts default to Operator for members and Admin for admins.'}{' '}
                  Blocking hides the computer and removes its assignment.
                </p>
                {boxes.isFetching ? (
                  <p role='status'>Loading computers…</p>
                ) : !ready ? (
                  <Button
                    variant='outline'
                    size='sm'
                    onClick={() => void boxes.refetch()}
                  >
                    Retry loading computers
                  </Button>
                ) : boxes.data?.boxes.length === 0 ? (
                  <p className='text-sm'>No computers available.</p>
                ) : (
                  boxes.data?.boxes.map((box) => {
                    const blocked = box.blocked.includes(uid)
                    const current = blocked
                      ? 'blocked'
                      : (box.users.find((u) => u.uid === uid)?.level ?? 'none')
                    const editing =
                      change?.kind === 'computer' && change.id === box.id
                    return (
                      <label
                        key={box.id}
                        className='flex items-center justify-between gap-3 py-2 text-sm'
                      >
                        <span className='min-w-0 truncate'>
                          {box.label}
                          <small className='block text-muted-foreground'>
                            {box.id}
                          </small>
                        </span>
                        <select
                          aria-label={box.label + ' access'}
                          className='rounded-md border bg-background px-2 py-1.5 disabled:opacity-50'
                          disabled={!!change && !editing}
                          value={editing ? change.level : current}
                          onChange={(e) => {
                            const level = e.target.value as Extract<
                              Change,
                              { kind: 'computer' }
                            >['level']
                            setChange(
                              level === current
                                ? undefined
                                : { kind: 'computer', id: box.id, level }
                            )
                          }}
                        >
                          {!blocked && (
                            <>
                              <option value='none'>Use default</option>
                              {(account.staffRoster ||
                                member.role === 'member') && (
                                <option value='operate'>Operator</option>
                              )}
                              <option value='administer'>Admin</option>
                            </>
                          )}
                          <option value='blocked'>Blocked</option>
                          {blocked && (
                            <option value='unblock'>Restore default</option>
                          )}
                        </select>
                      </label>
                    )
                  })
                )}
              </fieldset>
            )}
          </>
        )}
        {save.isError && (
          <p role='alert' className='text-sm text-destructive'>
            Couldn’t confirm the change. Close and reload to check current
            access.
          </p>
        )}
        <DialogFooter className='border-t pt-4'>
          {!account.staffRoster && !account.versionedGrants && !change && (
            <Button
              disabled={save.isPending}
              variant='ghost'
              className='text-destructive sm:me-auto'
              onClick={() => setChange({ kind: 'remove' })}
            >
              Remove
            </Button>
          )}
          <Button
            variant='outline'
            disabled={save.isPending}
            onClick={() => (removing ? setChange(undefined) : setOpen(false))}
          >
            Cancel
          </Button>
          <Button
            variant={removing ? 'destructive' : 'default'}
            disabled={
              !change ||
              save.isPending ||
              save.isError ||
              (change.kind === 'computer' && !ready)
            }
            onClick={() => change && save.mutate(change)}
          >
            {removing ? 'Confirm removal' : 'Save changes'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
