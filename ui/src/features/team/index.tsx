import { Fragment, useState } from 'react'
import { getRouteApi } from '@tanstack/react-router'
import { toast } from 'sonner'
import {
  type Team as TeamData,
  type TeamMember,
  useTeam,
} from '@/lib/console-api'
import { initials, since } from '@/lib/format'
import { matches } from '@/lib/search'
import { useSetBoxAccess, useSetBoxBlocked } from '@/lib/team-api'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { CollectionToolbar, NoMatch } from '@/components/collection-toolbar'
import { Page, QueryView } from '@/components/page'
import { Activity } from './activity'
import { Invite, InviteActions } from './invite'
import { RoleControl } from './role'
import { SigninRuleCard } from './signin-rule'

const roleLabel = { owner: 'Owner', admin: 'Admin', member: 'Member' }
const route = getRouteApi('/_authenticated/team')

export function Team() {
  const { account } = route.useSearch()
  const navigate = route.useNavigate()
  const query = useTeam(account)
  const team = query.data
  const [search, setSearch] = useState('')
  return (
    <Page
      title='Team'
      description={
        team &&
        (team.seatsIncluded === null
          ? `${team.members.length} ${team.members.length === 1 ? 'person' : 'people'}.`
          : `${team.members.length} of ${team.seatsIncluded} seats used.`)
      }
    >
      <CollectionToolbar
        search={search}
        onSearch={setSearch}
        label='Search people by name or email'
        action={
          team && team.account?.role !== 'member' && <Invite team={team} />
        }
      />
      <QueryView query={query} what='The team list'>
        {(data) => (
          <>
            {data.accounts && data.accounts.length > 1 && data.account && (
              <AccountPicker
                accounts={data.accounts}
                value={data.account.id}
                onPick={(id) => navigate({ search: { account: id } })}
              />
            )}
            {data.signinRule && <SigninRuleCard team={data} />}
            <People
              key={`${data.account?.id}-${data.members.length}`}
              team={data}
              search={search}
            />
            {data.account && data.account.role !== 'member' && (
              <Activity account={data.account.id} />
            )}
          </>
        )}
      </QueryView>
    </Page>
  )
}

// A person in more than one account (staff are in Arc Forge's and the
// Golden Test's) picks which team to see.
function AccountPicker({
  accounts,
  value,
  onPick,
}: {
  accounts: { id: string; name: string }[]
  value: string
  onPick: (id: string) => void
}) {
  return (
    <label className='mb-4 flex max-w-sm flex-col gap-1 text-sm font-medium'>
      Account
      <select
        className='rounded-md border bg-background p-2 font-normal'
        value={value}
        onChange={(e) => onPick(e.target.value)}
      >
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </select>
    </label>
  )
}

// One row per person. A tap on the name shows which agents they can open.
// No role opens an agent by itself, not even Owner: each person is on an
// agent's list or not. On the agent, a Member uses it (operate); an Owner or
// Admin also administers it (administer).
const keyOf = (m: TeamMember) => m.uid ?? m.inviteId ?? m.email

function People({ team, search }: { team: TeamData; search: string }) {
  const [members, setMembers] = useState(team.members)
  const [openRow, setOpenRow] = useState<string | null>(null)
  const setAccess = useSetBoxAccess()
  const setBlocked = useSetBoxBlocked()
  // The demo has no account: the switch changes the screen only.
  const live = !!team.account
  const manager = !live || team.account?.role !== 'member'
  const viewer = team.account?.role

  // The Worker's rule (ui/worker/authz.ts mayBlock): nobody blocks an Owner,
  // an Admin blocks Users only and never themselves.
  function mayBlock(m: TeamMember) {
    if (!live || !m.uid || m.role === 'owner' || m.uid === team.me) return false
    return viewer === 'owner' || (viewer === 'admin' && m.role === 'member')
  }

  async function block(member: TeamMember, claw: string, on: boolean) {
    if (!team.account || !member.uid) return
    const label = team.claws.find((c) => c.name === claw)?.label ?? claw
    try {
      await setBlocked.mutateAsync({
        accountId: team.account.id,
        boxId: claw,
        uid: member.uid,
        blocked: on,
      })
      setMembers((all) =>
        all.map((m) =>
          keyOf(m) !== keyOf(member)
            ? m
            : {
                ...m,
                claws: on ? m.claws.filter((c) => c !== claw) : m.claws,
                blocked: on
                  ? [...(m.blocked ?? []), claw]
                  : (m.blocked ?? []).filter((c) => c !== claw),
              }
        )
      )
      toast(
        on
          ? `${label} is now hidden from ${member.name}, and they cannot open it. The agent gets the change at its next update.`
          : `${member.name} is no longer blocked from ${label}. Turn on access to let them open it.`
      )
    } catch (e) {
      toast.error(
        `Not saved: ${e instanceof Error && e.message ? e.message : 'try again'}`
      )
    }
  }

  function show(member: TeamMember, claw: string, on: boolean) {
    setMembers((all) =>
      all.map((m) =>
        keyOf(m) !== keyOf(member)
          ? m
          : {
              ...m,
              claws: on
                ? [...m.claws, claw]
                : m.claws.filter((c) => c !== claw),
            }
      )
    )
  }

  async function toggle(member: TeamMember, claw: string, on: boolean) {
    show(member, claw, on)
    if (!live || !team.account || !member.uid) {
      toast(`${member.name}: access ${on ? 'added' : 'removed'} (demo)`)
      return
    }
    const label = team.claws.find((c) => c.name === claw)?.label ?? claw
    try {
      await setAccess.mutateAsync({
        accountId: team.account.id,
        boxId: claw,
        uid: member.uid,
        level: on
          ? member.role === 'member'
            ? 'operate'
            : 'administer'
          : null,
      })
      toast(
        `${member.name} ${on ? 'can now open' : 'can no longer open'} ${label}. The agent gets the change at its next update.`
      )
    } catch (e) {
      show(member, claw, !on)
      toast.error(
        `Not saved: ${e instanceof Error && e.message ? e.message : 'try again'}`
      )
    }
  }

  const shown = members.filter((m) => matches(search, m.name, m.email))
  if (shown.length === 0) return <NoMatch search={search} />

  return (
    <div className='rounded-xl border bg-card'>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead className='ps-4'>Person</TableHead>
            <TableHead>Role</TableHead>
            <TableHead>Agents</TableHead>
            <TableHead className='pe-4 max-sm:hidden'>Last sign-in</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map((m) => {
            const open = openRow === keyOf(m)
            return (
              <Fragment key={keyOf(m)}>
                <TableRow className={cn(open && 'border-b-0')}>
                  <TableCell className='ps-4'>
                    <button
                      type='button'
                      aria-expanded={open}
                      onClick={() => setOpenRow(open ? null : keyOf(m))}
                      className='flex min-h-11 cursor-pointer items-center gap-3 rounded-sm text-start outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50'
                    >
                      <span className='flex size-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold'>
                        {initials(m.name)}
                      </span>
                      <span className='min-w-0'>
                        <span className='block truncate font-medium'>
                          {m.name}
                        </span>
                        <span className='block truncate text-xs text-muted-foreground'>
                          {m.invited ? 'Invited' : m.email}
                        </span>
                      </span>
                    </button>
                  </TableCell>
                  <TableCell>
                    <Badge variant='secondary'>{roleLabel[m.role]}</Badge>
                  </TableCell>
                  <TableCell className='text-muted-foreground'>
                    {m.claws.length} of {team.claws.length}
                  </TableCell>
                  <TableCell className='pe-4 text-muted-foreground max-sm:hidden'>
                    {m.lastSignIn ? since(m.lastSignIn) : '—'}
                  </TableCell>
                </TableRow>
                {open && (
                  <TableRow className='hover:bg-transparent'>
                    <TableCell colSpan={4} className='px-4 ps-15 pb-4'>
                      <div className='max-w-md space-y-2 whitespace-normal'>
                        {m.inviteId && team.account ? (
                          <InviteActions
                            accountId={team.account.id}
                            inviteId={m.inviteId}
                            email={m.email}
                          />
                        ) : (
                          <>
                            {team.claws.map((c) => {
                              const blocked = !!m.blocked?.includes(c.name)
                              return (
                                <div
                                  key={c.name}
                                  className='flex items-center justify-between gap-3 text-sm'
                                >
                                  <span className='min-w-0'>
                                    {c.label}
                                    {blocked && (
                                      <span className='block text-xs text-muted-foreground'>
                                        Hidden and blocked
                                      </span>
                                    )}
                                  </span>
                                  <span className='flex shrink-0 items-center gap-2'>
                                    {mayBlock(m) && (
                                      <Button
                                        type='button'
                                        variant='ghost'
                                        size='sm'
                                        disabled={setBlocked.isPending}
                                        onClick={() =>
                                          block(m, c.name, !blocked)
                                        }
                                      >
                                        {blocked ? 'Unblock' : 'Block'}
                                      </Button>
                                    )}
                                    <Switch
                                      aria-label={`${m.name} can open ${c.label}`}
                                      checked={m.claws.includes(c.name)}
                                      disabled={
                                        !manager ||
                                        blocked ||
                                        setAccess.isPending
                                      }
                                      onCheckedChange={(v) =>
                                        toggle(m, c.name, v)
                                      }
                                    />
                                  </span>
                                </div>
                              )
                            })}
                            {team.account?.role === 'owner' && m.uid && (
                              <RoleControl
                                accountId={team.account.id}
                                uid={m.uid}
                                name={m.name}
                                role={m.role}
                              />
                            )}
                          </>
                        )}
                      </div>
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
