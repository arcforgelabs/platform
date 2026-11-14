import { Fragment, useState } from 'react'
import { toast } from 'sonner'
import {
  type Team as TeamData,
  type TeamMember,
  useTeam,
} from '@/lib/console-api'
import { initials, since } from '@/lib/format'
import { matches } from '@/lib/search'
import { cn } from '@/lib/utils'
import { Badge } from '@/components/ui/badge'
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
import { Invite, InviteActions } from './invite'
import { RoleControl } from './role'
import { SigninRuleCard } from './signin-rule'

const roleLabel = { owner: 'Owner', admin: 'Admin', member: 'Member' }

export function Team() {
  const query = useTeam()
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
            {data.signinRule && <SigninRuleCard team={data} />}
            <People key={data.members.length} team={data} search={search} />
          </>
        )}
      </QueryView>
    </Page>
  )
}

// One row per person. A tap on the name shows which agents they can open.
// No role opens an agent by itself, not even Owner: each person is on an
// agent's list or not.
const keyOf = (m: TeamMember) => m.uid ?? m.inviteId ?? m.email

function People({ team, search }: { team: TeamData; search: string }) {
  const [members, setMembers] = useState(team.members)
  const [openRow, setOpenRow] = useState<string | null>(null)

  function toggle(member: TeamMember, claw: string, on: boolean) {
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
    toast(`${member.name}: access ${on ? 'added' : 'removed'} (not saved yet)`)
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
                            {team.claws.map((c) => (
                              <label
                                key={c.name}
                                className='flex items-center justify-between gap-3 text-sm'
                              >
                                {c.label}
                                <Switch
                                  aria-label={`${m.name} can open ${c.label}`}
                                  checked={m.claws.includes(c.name)}
                                  onCheckedChange={(v) => toggle(m, c.name, v)}
                                />
                              </label>
                            ))}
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
