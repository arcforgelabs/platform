import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { UserRoundMinus } from 'lucide-react'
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
  const roleChoice = change?.kind === 'role' ? change.role : member.role
  const defaultAccess = account.staffRoster
    ? 'No access'
    : member.role === 'admin'
      ? 'Admin'
      : 'Operator'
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
      <DialogContent className='max-h-[90dvh] gap-5 overflow-y-auto rounded-2xl p-5 sm:max-w-xl sm:p-6'>
        <DialogHeader className='text-left'>
          <DialogTitle>
            {removing ? 'Remove member?' : 'Manage access'}
          </DialogTitle>
          <DialogDescription className='break-words'>
            <span className='font-medium text-foreground'>{member.name}</span> ·{' '}
            {account.name}
            <span className='block text-xs'>{member.email}</span>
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
              <div className='grid grid-cols-2 gap-2'>
                {(['member', 'admin'] as const).map((role) => {
                  const active = roleChoice === role
                  return (
                    <button
                      type='button'
                      key={role}
                      className={
                        'rounded-xl border p-3 text-start text-sm disabled:cursor-not-allowed ' +
                        (active
                          ? 'border-primary/70 bg-primary/5'
                          : 'border-border hover:bg-muted')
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
                      <span className='flex items-center justify-between font-medium'>
                        {role === 'admin' ? 'Admin' : 'Member'}
                        <span
                          aria-hidden
                          className={
                            active
                              ? 'size-3.5 rounded-full border-4 border-primary bg-background'
                              : 'size-3.5 rounded-full border border-muted-foreground'
                          }
                        />
                      </span>
                      <span
                        aria-hidden
                        className='mt-1 block text-xs font-normal text-muted-foreground'
                      >
                        {role === 'admin'
                          ? 'Manage members and access'
                          : 'Use permitted computers'}
                      </span>
                    </button>
                  )
                })}
              </div>
              {account.role !== 'owner' && (
                <p className='mt-2 text-xs text-muted-foreground'>
                  Only owners can change organisation roles.
                </p>
              )}
              {account.versionedGrants && account.role === 'owner' && (
                <p className='mt-2 text-xs text-muted-foreground'>
                  Save role changes before editing computer access.
                </p>
              )}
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
                <p className='my-2 grid text-sm' role='status'>
                  <span
                    className={
                      'col-start-1 row-start-1 text-muted-foreground' +
                      (change?.kind === 'role' ? ' invisible' : '')
                    }
                  >
                    {account.staffRoster
                      ? 'Staff need an explicit assignment.'
                      : 'Computers inherit the organisation role unless you override it.'}
                  </span>
                  <span
                    className={
                      'col-start-1 row-start-1' +
                      (change?.kind === 'role' ? '' : ' invisible')
                    }
                  >
                    Save the role change before editing computer access.
                  </span>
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
                        className='flex flex-wrap items-center justify-between gap-2 border-t py-3 text-sm'
                      >
                        <span className='min-w-0 truncate'>
                          {box.label}
                          <small className='block text-muted-foreground'>
                            {box.id}
                          </small>
                        </span>
                        <select
                          aria-label={box.label + ' access'}
                          className='h-9 max-w-full rounded-lg border bg-card px-2 text-sm disabled:opacity-50'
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
                              <option value='none'>
                                {defaultAccess} (default)
                              </option>
                              {(account.staffRoster ||
                                member.role === 'member') && (
                                <option value='operate'>Operator</option>
                              )}
                              <option value='administer'>Admin</option>
                            </>
                          )}
                          <option value='blocked'>Blocked</option>
                          {blocked && (
                            <option value='unblock'>
                              Restore default ({defaultAccess})
                            </option>
                          )}
                        </select>
                      </label>
                    )
                  })
                )}
                {ready && !!boxes.data?.boxes.length && (
                  <p className='border-t pt-3 text-xs text-muted-foreground'>
                    Blocking hides a computer and removes its assignment.
                  </p>
                )}
                {!account.staffRoster && account.role === 'owner' && (
                  <div className='mt-3'>
                    <FutureAction>Set access for future computers</FutureAction>
                  </div>
                )}
                {change?.kind === 'computer' && (
                  <p role='status' className='mt-2 text-sm'>
                    Save this change before editing another computer.
                  </p>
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
        <DialogFooter className='flex-row flex-wrap items-center justify-end border-t pt-4'>
          {!account.staffRoster && !account.versionedGrants && !removing && (
            <Button
              disabled={save.isPending || !!change}
              variant='outline'
              className='me-auto w-full border-rose-600/35 text-rose-700 hover:bg-rose-50 hover:text-rose-800 focus-visible:ring-rose-500/40 sm:w-auto dark:border-rose-400/35 dark:bg-transparent dark:text-rose-300 dark:hover:bg-rose-400/10 dark:hover:text-rose-200'
              onClick={() => setChange({ kind: 'remove' })}
            >
              <UserRoundMinus aria-hidden />
              Remove from organisation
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
